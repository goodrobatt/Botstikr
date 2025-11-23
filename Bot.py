import logging
import traceback
import random
import string
import sqlite3
import json
from io import BytesIO
from PIL import Image
from telegram import Update, InputSticker, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from telegram.error import TelegramError

# تنظیمات
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# تنظیمات اصلی
OWNER_ID = 6479704151
BOT_TOKEN = "7996808562:AAG8SNmVCl-4Bt7i2Awthni5_JIY6TQouVU"
MAX_FILE_SIZE = 2.5 * 1024 * 1024
DATABASE_NAME = "stickers_bot.db"

# متن‌های پیش‌فرض
DEFAULT_TEXTS = {
    "start_message": "🤖 به ربات استیکر ساز خوش آمدید!",
    "access_denied": "❌ شما دسترسی به این ربات را ندارید.\n\nبرای دسترسی با مالک ربات تماس بگیرید."
}

def init_database():
    """ایجاد جداول دیتابیس"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sticker_packs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            pack_name TEXT NOT NULL,
            pack_id TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            title TEXT NOT NULL
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            added_by INTEGER NOT NULL,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bot_texts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text_key TEXT UNIQUE NOT NULL,
            text_value TEXT NOT NULL
        )
    ''')
    
    for key, value in DEFAULT_TEXTS.items():
        cursor.execute('INSERT OR IGNORE INTO bot_texts (text_key, text_value) VALUES (?, ?)', (key, value))
    
    cursor.execute('INSERT OR IGNORE INTO admins (user_id, username, added_by) VALUES (?, ?, ?)', 
                   (OWNER_ID, 'AaAAlexanderr', OWNER_ID))
    
    conn.commit()
    conn.close()

init_database()

def get_bot_text(text_key):
    """دریافت متن از دیتابیس"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT text_value FROM bot_texts WHERE text_key = ?', (text_key,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else DEFAULT_TEXTS.get(text_key, "متن یافت نشد")

def update_bot_text(text_key, text_value):
    """آپدیت متن در دیتابیس"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('INSERT OR REPLACE INTO bot_texts (text_key, text_value) VALUES (?, ?)', (text_key, text_value))
    conn.commit()
    conn.close()

def is_admin(user_id):
    """بررسی آیا کاربر ادمین هست"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM admins WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def get_all_admins():
    """دریافت لیست تمام ادمین‌ها"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT user_id, username FROM admins')
    admins = cursor.fetchall()
    conn.close()
    return admins

def add_admin(user_id, username, added_by):
    """افزودن ادمین جدید"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('INSERT OR IGNORE INTO admins (user_id, username, added_by) VALUES (?, ?, ?)', 
                   (user_id, username, added_by))
    conn.commit()
    conn.close()

def remove_admin(user_id):
    """حذف ادمین"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM admins WHERE user_id = ? AND user_id != ?', (user_id, OWNER_ID))
    conn.commit()
    conn.close()

async def check_admin_access(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بررسی دسترسی ادمین"""
    user_id = update.effective_user.id
    if not is_admin(user_id):
        if hasattr(update, 'callback_query') and update.callback_query:
            await update.callback_query.answer("❌ دسترسی denied!", show_alert=True)
        elif hasattr(update, 'message') and update.message:
            await update.message.reply_text(get_bot_text("access_denied"))
        return False
    return True

def generate_pack_id():
    """تولید آیدی پک"""
    chars = string.ascii_lowercase + string.digits
    random_chars = ''.join(random.choice(chars) for _ in range(8))
    return f'sticker_{random_chars}_by_Mooosic_bot'

async def process_image(document_file, mime_type):
    """پردازش عکس"""
    try:
        file_bytes = BytesIO()
        await document_file.download_to_memory(file_bytes)
        file_size = file_bytes.getbuffer().nbytes
        
        if file_size > MAX_FILE_SIZE:
            return None, f"حجم فایل ({file_size/1024/1024:.1f} MB) بیشتر از 2.5 MB است"
        
        image = Image.open(file_bytes)
        
        if mime_type == 'image/png':
            if image.mode != 'RGBA':
                image = image.convert('RGBA')
            
            if image.width > 512 or image.height > 512:
                image.thumbnail((512, 512), Image.Resampling.LANCZOS)
            
            output = BytesIO()
            image.save(output, format='PNG')
            output.seek(0)
            
            return output, "فایل PNG با موفقیت پردازش شد"
        
        else:
            if image.mode in ('RGBA', 'LA'):
                background = Image.new('RGB', image.size, (255, 255, 255))
                background.paste(image, mask=image.split()[-1])
                image = background
            elif image.mode != 'RGB':
                image = image.convert('RGB')
            
            if image.width > 512 or image.height > 512:
                image.thumbnail((512, 512), Image.Resampling.LANCZOS)
            
            output = BytesIO()
            image.save(output, format='WebP', quality=85)
            output.seek(0)
            
            return output, f"فایل {mime_type} به WebP تبدیل شد"
        
    except Exception as e:
        return None, f"خطا در پردازش عکس: {str(e)}"

def save_sticker_pack(user_id, pack_name, pack_id, title):
    """ذخیره پک در دیتابیس"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('INSERT INTO sticker_packs (user_id, pack_name, pack_id, title) VALUES (?, ?, ?, ?)', 
                   (user_id, pack_name, pack_id, title))
    conn.commit()
    conn.close()

def get_user_sticker_packs(user_id):
    """دریافت پک‌های کاربر"""
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT pack_name, pack_id, title FROM sticker_packs WHERE user_id = ? ORDER BY created_at DESC', (user_id,))
    packs = cursor.fetchall()
    conn.close()
    return packs

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """منوی اصلی"""
    if not await check_admin_access(update, context):
        return
    
    keyboard = [
        [InlineKeyboardButton("🎨 ساخت پک استیکر", callback_data="create_pack")],
        [InlineKeyboardButton("📋 لیست استیکرهای من", callback_data="list_stickers")],
        [InlineKeyboardButton("⚙️ تنظیمات", callback_data="settings")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(get_bot_text("start_message"), reply_markup=reply_markup)

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مدیریت کلیک دکمه‌ها"""
    if not await check_admin_access(update, context):
        return
    
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    
    if query.data == "create_pack":
        await query.edit_message_text("📝 لطفاً یک نام برای پک استیکر انتخاب کنید:")
        context.user_data['waiting_for_pack_name'] = True
        
    elif query.data == "list_stickers":
        packs = get_user_sticker_packs(user_id)
        
        if not packs:
            keyboard = [[InlineKeyboardButton("🔙 منوی اصلی", callback_data="main_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text("📭 شما هنوز هیچ استیکری ایجاد نکرده‌اید.", reply_markup=reply_markup)
            return
        
        message = "📋 لیست استیکرهای شما:\n\n"
        for i, (pack_name, pack_id, title) in enumerate(packs, 1):
            message += f"{i}. {title}\n🔗 https://t.me/addstickers/{pack_id}\n\n"
        
        keyboard = [[InlineKeyboardButton("🔙 منوی اصلی", callback_data="main_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(message, reply_markup=reply_markup)
        
    elif query.data == "settings":
        keyboard = [
            [InlineKeyboardButton("👥 مدیریت ادمین‌ها", callback_data="admin_management")],
            [InlineKeyboardButton("📝 مدیریت متن‌ها", callback_data="text_management")],
            [InlineKeyboardButton("📊 آمار ربات", callback_data="bot_stats")],
            [InlineKeyboardButton("🔙 منوی اصلی", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("⚙️ تنظیمات ربات", reply_markup=reply_markup)
    
    elif query.data == "admin_management":
        admins = get_all_admins()
        
        message = "👥 لیست ادمین‌ها:\n\n"
        for i, (admin_id, username) in enumerate(admins, 1):
            status = "👑 مالک" if admin_id == OWNER_ID else "🛠️ ادمین"
            message += f"{i}. {status} - ID: {admin_id}"
            if username:
                message += f" - @{username}"
            message += "\n"
        
        keyboard = [
            [InlineKeyboardButton("➕ افزودن ادمین", callback_data="add_admin")],
            [InlineKeyboardButton("➖ حذف ادمین", callback_data="remove_admin")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(message, reply_markup=reply_markup)
    
    elif query.data == "text_management":
        keyboard = [
            [InlineKeyboardButton("✏️ ویرایش متن استارت", callback_data="edit_start_text")],
            [InlineKeyboardButton("✏️ ویرایش متن دسترسی", callback_data="edit_access_text")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        current_start = get_bot_text("start_message")
        current_access = get_bot_text("access_denied")
        
        message = (
            "📝 مدیریت متن‌های ربات\n\n"
            f"📋 متن فعلی استارت:\n{current_start}\n\n"
            f"📋 متن فعلی دسترسی:\n{current_access}"
        )
        
        await query.edit_message_text(message, reply_markup=reply_markup)
    
    elif query.data == "edit_start_text":
        current_text = get_bot_text("start_message")
        await query.edit_message_text(
            f"✏️ ویرایش متن استارت\n\n"
            f"متن فعلی:\n{current_text}\n\n"
            "لطفاً متن جدید را ارسال کنید:"
        )
        context.user_data['editing_text'] = "start_message"
        context.user_data['waiting_for_text_edit'] = True
        
    elif query.data == "edit_access_text":
        current_text = get_bot_text("access_denied")
        await query.edit_message_text(
            f"✏️ ویرایش متن دسترسی\n\n"
            f"متن فعلی:\n{current_text}\n\n"
            "لطفاً متن جدید را ارسال کنید:"
        )
        context.user_data['editing_text'] = "access_denied"
        context.user_data['waiting_for_text_edit'] = True
    
    elif query.data == "add_admin":
        await query.edit_message_text(
            "➕ افزودن ادمین جدید\n\n"
            "لطفاً آیدی عددی کاربر را ارسال کنید:"
        )
        context.user_data['waiting_for_admin_info'] = True
        
    elif query.data == "remove_admin":
        admins = get_all_admins()
        keyboard = []
        
        for admin_id, username in admins:
            if admin_id != OWNER_ID:
                label = f"➖ {admin_id}"
                if username:
                    label = f"➖ @{username}"
                keyboard.append([InlineKeyboardButton(label, callback_data=f"remove_{admin_id}")])
        
        keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="admin_management")])
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("➖ انتخاب ادمین برای حذف:", reply_markup=reply_markup)
    
    elif query.data.startswith("remove_"):
        admin_id = int(query.data.replace("remove_", ""))
        remove_admin(admin_id)
        await query.answer("✅ ادمین حذف شد", show_alert=True)
        
        # بازگشت به منوی مدیریت ادمین
        admins = get_all_admins()
        message = "👥 لیست ادمین‌ها:\n\n"
        for i, (admin_id, username) in enumerate(admins, 1):
            status = "👑 مالک" if admin_id == OWNER_ID else "🛠️ ادمین"
            message += f"{i}. {status} - ID: {admin_id}"
            if username:
                message += f" - @{username}"
            message += "\n"
        
        keyboard = [
            [InlineKeyboardButton("➕ افزودن ادمین", callback_data="add_admin")],
            [InlineKeyboardButton("➖ حذف ادمین", callback_data="remove_admin")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(message, reply_markup=reply_markup)
        
    elif query.data == "bot_stats":
        conn = sqlite3.connect(DATABASE_NAME)
        cursor = conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM sticker_packs')
        total_packs = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM admins')
        total_admins = cursor.fetchone()[0]
        
        conn.close()
        
        message = (
            f"📊 آمار ربات:\n\n"
            f"📦 تعداد پک‌های ساخته شده: {total_packs}\n"
            f"👥 تعداد ادمین‌ها: {total_admins}\n"
            f"👑 مالک ربات: {OWNER_ID}"
        )
        
        keyboard = [[InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(message, reply_markup=reply_markup)
        
    elif query.data == "main_menu":
        keyboard = [
            [InlineKeyboardButton("🎨 ساخت پک استیکر", callback_data="create_pack")],
            [InlineKeyboardButton("📋 لیست استیکرهای من", callback_data="list_stickers")],
            [InlineKeyboardButton("⚙️ تنظیمات", callback_data="settings")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(get_bot_text("start_message"), reply_markup=reply_markup)
    
    elif query.data == "create_now":
        user = query.from_user
        pack_title = context.user_data.get('pack_title')
        processed_images = context.user_data.get('processed_images', [])
        
        if not processed_images:
            await query.edit_message_text("❌ هیچ استیکری برای ایجاد پک وجود ندارد.")
            return
        
        try:
            await query.edit_message_text("🔄 در حال ایجاد پک استیکر...")
            
            pack_id = generate_pack_id()
            pack_name = f"پک استیکر {user.first_name}"
            
            sticker_files = []
            for processed_image in processed_images:
                sticker_file = await context.bot.upload_sticker_file(
                    user_id=user.id,
                    sticker=processed_image,
                    sticker_format="static"
                )
                sticker_files.append(sticker_file)
            
            sticker_set = await context.bot.create_new_sticker_set(
                user_id=user.id,
                name=pack_id,
                title=pack_title,
                stickers=[
                    InputSticker(sticker=sticker_file.file_id, emoji_list=["👍"])
                    for sticker_file in sticker_files
                ],
                sticker_format="static"
            )
            
            save_sticker_pack(user.id, pack_name, pack_id, pack_title)
            
            success_message = (
                f"✅ پک استیکر با موفقیت ایجاد شد!\n\n"
                f"📦 نام پک: {pack_title}\n"
                f"🆔 آیدی پک: {pack_id}\n"
                f"🔗 لینک: https://t.me/addstickers/{pack_id}"
            )
            
            keyboard = [[InlineKeyboardButton("🏠 منوی اصلی", callback_data="main_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(success_message, reply_markup=reply_markup)
            
            for key in ['pack_title', 'waiting_for_image', 'sticker_count', 'processed_images']:
                context.user_data.pop(key, None)
            
        except TelegramError as e:
            await query.edit_message_text("❌ خطا در ایجاد پک استیکر.")
            logger.error(f"خطای تلگرام: {e}")
            
        except Exception as e:
            await query.edit_message_text("❌ خطای غیرمنتظره‌ای رخ داد.")
            logger.error(f"خطا: {e}")
    
    elif query.data == "cancel_operation":
        context.user_data.clear()
        await query.edit_message_text("❌ عملیات لغو شد.")

async def handle_text_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مدیریت تمام پیام‌های متنی"""
    if not await check_admin_access(update, context):
        return
    
    user_id = update.message.from_user.id
    text = update.message.text
    
    # اولویت ۱: اگر در حال دریافت نام پک هستیم
    if context.user_data.get('waiting_for_pack_name'):
        context.user_data['pack_title'] = text
        context.user_data['waiting_for_pack_name'] = False
        context.user_data['waiting_for_image'] = True
        context.user_data['sticker_count'] = 0
        context.user_data['processed_images'] = []
        
        await update.message.reply_text(
            "📤 لطفاً تصاویر را به صورت فایل ارسال کنید:\n\n"
            "⚠️ محدودیت‌ها:\n• حداکثر حجم: 2.5 MB\n• فرمت‌های مجاز: PNG, JPG, WebP"
        )
        return
    
    # اولویت ۲: اگر در حال دریافت آیدی ادمین هستیم
    elif context.user_data.get('waiting_for_admin_info'):
        try:
            user_id_to_add = int(text)
            add_admin(user_id_to_add, None, user_id)
            
            # بازگشت به منوی مدیریت ادمین
            admins = get_all_admins()
            message = "👥 لیست ادمین‌ها:\n\n"
            for i, (admin_id, username) in enumerate(admins, 1):
                status = "👑 مالک" if admin_id == OWNER_ID else "🛠️ ادمین"
                message += f"{i}. {status} - ID: {admin_id}"
                if username:
                    message += f" - @{username}"
                message += "\n"
            
            keyboard = [
                [InlineKeyboardButton("➕ افزودن ادمین", callback_data="add_admin")],
                [InlineKeyboardButton("➖ حذف ادمین", callback_data="remove_admin")],
                [InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(f"✅ ادمین با آیدی {user_id_to_add} اضافه شد.\n\n{message}", reply_markup=reply_markup)
            
            context.user_data.pop('waiting_for_admin_info', None)
            
        except ValueError:
            await update.message.reply_text("❌ لطفاً یک آیدی عددی معتبر وارد کنید.")
        except Exception as e:
            await update.message.reply_text("❌ خطا در افزودن ادمین.")
            logger.error(f"خطا: {e}")
        return
    
    # اولویت ۳: اگر در حال ویرایش متن هستیم
    elif context.user_data.get('waiting_for_text_edit'):
        text_key = context.user_data.get('editing_text')
        if text_key:
            update_bot_text(text_key, text)
            
            # بازگشت به منوی مدیریت متن
            keyboard = [
                [InlineKeyboardButton("✏️ ویرایش متن استارت", callback_data="edit_start_text")],
                [InlineKeyboardButton("✏️ ویرایش متن دسترسی", callback_data="edit_access_text")],
                [InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            current_start = get_bot_text("start_message")
            current_access = get_bot_text("access_denied")
            
            message = (
                f"✅ متن با موفقیت به‌روز شد!\n\n"
                f"📋 متن جدید استارت:\n{current_start}\n\n"
                f"📋 متن جدید دسترسی:\n{current_access}"
            )
            
            await update.message.reply_text(message, reply_markup=reply_markup)
            
            context.user_data.pop('waiting_for_text_edit', None)
            context.user_data.pop('editing_text', None)
        return

async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دریافت عکس"""
    if not await check_admin_access(update, context):
        return
        
    if not context.user_data.get('waiting_for_image'):
        return
        
    try:
        if not update.message.document or not update.message.document.mime_type.startswith('image/'):
            await update.message.reply_text("❌ لطفاً یک تصویر را به صورت فایل ارسال کنید.")
            return

        document_file = await update.message.document.get_file()
        mime_type = update.message.document.mime_type
        
        processed_image, process_message = await process_image(document_file, mime_type)
        
        if not processed_image:
            await update.message.reply_text(f"❌ {process_message}")
            return
        
        context.user_data['processed_images'].append(processed_image)
        context.user_data['sticker_count'] += 1
        
        keyboard = [
            [InlineKeyboardButton("🚀 ایجاد پک", callback_data="create_now")],
            [InlineKeyboardButton("❌ لغو عملیات", callback_data="cancel_operation")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            f"✅ {process_message}\n"
            f"📊 تعداد استیکرها: {context.user_data['sticker_count']}\n\n"
            "به ارسال فایل‌ها ادامه دهید یا برای ایجاد پک از دکمه زیر استفاده کنید:",
            reply_markup=reply_markup
        )
        
    except Exception as e:
        await update.message.reply_text("❌ خطا در پردازش فایل")
        logger.error(f"خطا: {e}")

def main():
    application = Application.builder().token(BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(handle_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_messages))
    application.add_handler(MessageHandler(filters.Document.IMAGE, handle_image))
    
    print("🤖 ربات استیکر ساز در حال اجراست...")
    print(f"👑 مالک ربات: {OWNER_ID}")
    application.run_polling()

if __name__ == "__main__":
    main()
