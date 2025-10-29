import logging
import json
import time
import schedule
from datetime import datetime, timedelta
import requests
import random
import sys
import os

# ===== НАСТРОЙКА ЛОГГИРОВАНИЯ =====
logging.basicConfig(
    level=logging.INFO,  
    format='%(asctime)s - %(levelname)s - %(message)s',  # Формат записи логов
    handlers=[
        logging.FileHandler('bot_errors.log', encoding='utf-8'),  # Запись в файл
        logging.StreamHandler(sys.stdout)  
    ]
)
logger = logging.getLogger(__name__)  # Создание логгера для этого модуля

# ===== КОНФИГУРАЦИЯ =====
BOT_TOKEN = "8205823230:AAHBwpE7fA0PNpWWwCLMCKWLlDYimEeDCkg"  
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"  

# Настройки обучения
DAILY_WORDS = 5  
REMINDER_TIME = "09:00"  

# ===== БАЗА ДАННЫХ  =====
class Database:
    """
    Класс для работы с данными пользователей.
    Использует JSON файл как простую базу данных.
    """
    def __init__(self):
        self.filename = "users_data.json"  # Основной файл данных
        self.backup_filename = "users_data_backup.json"  # Файл для резервной копии
        self.data = self.load_data()  # Загрузка данных при инициализации
    
    def load_data(self):
        """Загрузка данных с обработкой ошибок"""
        try:
            # Проверяем существование файла
            if os.path.exists(self.filename):
                with open(self.filename, 'r', encoding='utf-8') as f:
                    data = json.load(f)  # Чтение и парсинг JSON
                    logger.info("✅ Данные успешно загружены")
                    return data
            else:
                logger.info("📁 Файл данных не найден, создаю новый")
                return {"users": {}, "statistics": {}}  # Структура по умолчанию
        except json.JSONDecodeError as e:
            # Ошибка парсинга JSON - поврежденный файл
            logger.error(f"❌ Ошибка чтения JSON: {e}")
            return self.load_backup()  # Пробуем загрузить backup
        except Exception as e:
            # Любая другая ошибка
            logger.error(f"❌ Критическая ошибка загрузки: {e}")
            return {"users": {}, "statistics": {}}
    
    def load_backup(self):
        """Загрузка из backup файла при ошибке основного"""
        try:
            if os.path.exists(self.backup_filename):
                with open(self.backup_filename, 'r', encoding='utf-8') as f:
                    logger.warning("⚠️ Загружаю данные из backup")
                    return json.load(f)
            return {"users": {}, "statistics": {}}  # Если backup тоже нет
        except Exception as e:
            logger.error(f"❌ Ошибка загрузки backup: {e}")
            return {"users": {}, "statistics": {}}
    
    def save_data(self):
        """Сохранение данных с созданием backup"""
        try:
            # Сначала сохраняем backup - заменяем старый backup текущими данными
            if os.path.exists(self.filename):
                os.replace(self.filename, self.backup_filename)
            
            # Сохраняем новые данные в основной файл
            with open(self.filename, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            
            logger.info("💾 Данные успешно сохранены")
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения: {e}")
            return False
    
    def get_user(self, user_id):
        """Получение данных пользователя или создание нового"""
        user_id_str = str(user_id)  # Приводим ID к строке (ключ в JSON)
        if user_id_str in self.data["users"]:
            return self.data["users"][user_id_str].copy()  # Возвращаем копию чтобы не менять оригинал
        else:
            # Создаем нового пользователя с данными по умолчанию
            return {
                "registered": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),  # Время регистрации
                "level": "beginner",  # Уровень обучения
                "daily_goal": DAILY_WORDS,  # Цель по словам в день
                "words_learned": 0,  # Всего изучено слов
                "exercises_done": 0,  # Всего выполнено упражнений
                "last_active": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),  # Последняя активность
                "daily_words_sent": False,  # Отправлены ли сегодня слова
                "current_exercise": None  # Текущее активное упражнение
            }
    
    def update_user(self, user_id, updates):
        """Обновление данных пользователя"""
        try:
            user_id_str = str(user_id)
            # Создаем запись если пользователя нет
            if user_id_str not in self.data["users"]:
                self.data["users"][user_id_str] = self.get_user(user_id)
            
            # Обновляем данные пользователя
            self.data["users"][user_id_str].update(updates)
            # Обновляем время последней активности
            self.data["users"][user_id_str]["last_active"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            # Автосохранение каждые 10 обновлений для надежности
            if len(self.data["users"]) % 10 == 0:
                self.save_data()
                
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка обновления пользователя {user_id}: {e}")
            return False

# ===== УЛУЧШЕННЫЙ КЛАСС КУРСА =====
class EnglishCourse:
    """
    Класс содержащий учебные материалы и методы для работы с ними
    """
    def __init__(self):
        self.levels = self.load_course_data()  # Загрузка данных курса
    
    def load_course_data(self):
        """Загрузка данных курса с fallback (резервными данными)"""
        base_course = {
            "beginner": {
                "words": [
                    # Каждое слово содержит: английское слово, перевод, пример использования и категорию
                    {"word": "Hello", "translation": "Привет", "example": "Hello, how are you?", "category": "Приветствия"},
                    {"word": "Goodbye", "translation": "До свидания", "example": "Goodbye, see you tomorrow!", "category": "Приветствия"},
                    {"word": "Thank you", "translation": "Спасибо", "example": "Thank you for your help.", "category": "Вежливость"},
                    {"word": "Please", "translation": "Пожалуйста", "example": "Please, help me.", "category": "Вежливость"},
                    {"word": "Sorry", "translation": "Извините", "example": "Sorry, I am late.", "category": "Вежливость"},
                    {"word": "Yes", "translation": "Да", "example": "Yes, I understand.", "category": "Основные"},
                    {"word": "No", "translation": "Нет", "example": "No, thank you.", "category": "Основные"},
                    {"word": "Good", "translation": "Хороший", "example": "This is good.", "category": "Прилагательные"},
                    {"word": "Bad", "translation": "Плохой", "example": "This is bad.", "category": "Прилагательные"},
                    {"word": "Big", "translation": "Большой", "example": "A big house.", "category": "Прилагательные"}
                ],
                "phrases": [  # Полезные фразы для диалогов
                    "How are you? - Как дела?",
                    "What is your name? - Как тебя зовут?",
                    "Where are you from? - Откуда ты?",
                    "I don't understand - Я не понимаю", 
                    "Can you help me? - Можешь помочь?"
                ]
            }
        }
        return base_course
    
    def get_daily_words(self, level="beginner", count=DAILY_WORDS):
        """Получение случайных слов для изучения на сегодня"""
        try:
            # Получаем слова для указанного уровня или beginner по умолчанию
            words = self.levels.get(level, self.levels["beginner"])["words"]
            # Возвращаем случайную выборку слов (не больше чем есть доступно)
            return random.sample(words, min(count, len(words)))
        except Exception as e:
            logger.error(f"❌ Ошибка получения слов: {e}")
            # Fallback: возвращаем первые N слов из уровня beginner
            return self.levels["beginner"]["words"][:count]
    
    def get_exercise(self, word):
        """Создание упражнения для слова"""
        exercises = [
            {
                "type": "translation",  # Тип: перевод с английского
                "question": f"📝 Переведите на русский: '{word['word']}'",
                "answer": word['translation'].lower(),  # Приводим к нижнему регистру для сравнения
                "hint": f"💡 Пример: {word['example']}"  # Подсказка с примером
            },
            {
                "type": "reverse_translation",  # Тип: перевод с русского
                "question": f"📝 Как будет '{word['translation']}' по-английски?",
                "answer": word['word'].lower(),  # Английское слово в нижнем регистре
                "hint": f"💡 Категория: {word['category']}"  # Подсказка с категорией
            }
        ]
        return random.choice(exercises)  # Случайный выбор типа упражнения

# ===== ОСНОВНЫЕ ФУНКЦИИ БОТА =====
db = Database()  # Создаем экземпляр базы данных
course = EnglishCourse()  # Создаем экземпляр курса

def send_message(chat_id, text, reply_markup=None, retry_count=3):
    """
    Улучшенная отправка сообщений с повторными попытками
    chat_id - ID чата для отправки
    text - текст сообщения
    reply_markup - клавиатура или другие элементы интерфейса
    retry_count - количество попыток отправки при ошибках
    """
    url = f"{BASE_URL}/sendMessage"  # URL для отправки сообщений
    data = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",  # Разрешаем HTML разметку в сообщениях
        "disable_web_page_preview": True  # Отключаем предпросмотр ссылок
    }
    if reply_markup:
        data["reply_markup"] = reply_markup  # Добавляем клавиатуру если есть
    
    # Цикл повторных попыток при ошибках
    for attempt in range(retry_count):
        try:
            response = requests.post(url, json=data, timeout=15)  # POST запрос с таймаутом
            result = response.json()  # Парсим JSON ответ
            
            if result.get("ok"):  # Проверяем успешность запроса
                logger.info(f"✅ Сообщение отправлено пользователю {chat_id}")
                return result
            else:
                # Обработка ошибок Telegram API
                error_description = result.get('description', 'Unknown error')
                logger.warning(f"⚠️ Ошибка Telegram API (попытка {attempt + 1}): {error_description}")
                
                if "retry after" in error_description.lower():
                    # Если Telegram просит подождать (лимит запросов)
                    wait_time = int(error_description.split()[-1])
                    time.sleep(wait_time)
                else:
                    time.sleep(2)  # Обычная пауза перед повторной попыткой
                    
        except requests.exceptions.Timeout:
            logger.warning(f"⏰ Таймаут при отправке (попытка {attempt + 1})")
            time.sleep(3)
        except requests.exceptions.ConnectionError:
            logger.warning(f"🔌 Ошибка соединения (попытка {attempt + 1})")
            time.sleep(5)
        except Exception as e:
            logger.error(f"❌ Неизвестная ошибка отправки: {e}")
            time.sleep(2)
    
    logger.error(f"❌ Не удалось отправить сообщение пользователю {chat_id} после {retry_count} попыток")
    return None

def create_keyboard(buttons):
    """Создает кастомную клавиатуру с кнопками"""
    keyboard = []
    for button_row in buttons:  # Проходим по каждому ряду кнопок
        keyboard.append([{"text": button} for button in button_row])  # Создаем кнопки в ряду
    return {"keyboard": keyboard, "resize_keyboard": True}  # Возвращаем клавиатуру с авто-размером

def get_updates(offset=None, timeout=25):
    """Улучшенное получение обновлений от Telegram с long polling"""
    url = f"{BASE_URL}/getUpdates"
    params = {"timeout": timeout, "offset": offset}  # Параметры: таймаут и offset для получения новых сообщений
    
    try:
        response = requests.get(url, params=params, timeout=timeout + 5)  # GET запрос
        if response.status_code == 200:
            return response.json()  # Возвращаем JSON с обновлениями
        else:
            logger.warning(f"⚠️ HTTP {response.status_code} при получении обновлений")
            return None
    except requests.exceptions.Timeout:
        logger.info("⏰ Таймаут при получении обновлений (нормально для long polling)")
        return None
    except requests.exceptions.ConnectionError:
        logger.warning("🔌 Ошибка соединения при получении обновлений")
        return None
    except Exception as e:
        logger.error(f"❌ Ошибка получения обновлений: {e}")
        return None

def handle_start(chat_id, user_name):
    """Обработчик команды /start - приветствие и настройка нового пользователя"""
    user_data = db.get_user(chat_id)  # Получаем или создаем пользователя
    
    welcome_text = f"""
🇬🇧 <b>Добро пожаловать в Engl_Bot, {user_name}!</b>

🎯 <i>Ваш персональный помощник в изучении английского</i>

<b>Что я умею:</b>
• 📚 Ежедневные слова и фразы
• 📝 Интерактивные упражнения  
• 💬 Практика диалогов
• 🎧 Советы по произношению
• 📊 Отслеживание прогресса

<b>Начните с кнопки "🎯 Слова на сегодня"!</b>
    """
    
    # Создаем основную клавиатуру меню
    keyboard = create_keyboard([
        ["🎯 Слова на сегодня"],  # Первый ряд - одна большая кнопка
        ["📝 Упражнение", "💬 Диалог"],  # Второй ряд - две кнопки
        ["📊 Прогресс", "🎧 Произношение"]  # Третий ряд - две кнопки
    ])
    
    send_message(chat_id, welcome_text, keyboard)  # Отправляем приветствие с клавиатурой
    db.update_user(chat_id, {"registered": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})  # Обновляем время регистрации

def send_daily_words(chat_id, user_data):
    """Отправляет ежедневные слова для изучения"""
    try:
        level = user_data.get("level", "beginner")  # Получаем уровень пользователя
        words = course.get_daily_words(level)  # Получаем слова для изучения
        
        text = "🎯 <b>СЛОВА НА СЕГОДНЯ</b>\n\n"  # Заголовок
        
        # Формируем список слов с нумерацией
        for i, word in enumerate(words, 1):
            text += f"<b>{i}. {word['word']}</b> - {word['translation']}\n"  # Слово и перевод
            text += f"   <i>Пример:</i> {word['example']}\n"  # Пример использования
            text += f"   <i>Категория:</i> {word['category']}\n\n"  # Категория слова
        
        text += f"📚 Сегодня вы изучили {len(words)} новых слов!"  # Итог
        
        # Обновляем статистику пользователя
        new_words_learned = user_data.get("words_learned", 0) + len(words)
        db.update_user(chat_id, {
            "words_learned": new_words_learned,  # Обновляем счетчик слов
            "daily_words_sent": True  # Отмечаем что слова отправлены
        })
        
        # Клавиатура для действий после изучения слов
        keyboard = create_keyboard([
            ["📝 Упражнение", "💬 Диалог"],  # Практика
            ["📊 Прогресс", "🎧 Произношение"],  # Дополнительные функции
            ["🎯 Слова на сегодня"]  # Повторное получение слов
        ])
        
        send_message(chat_id, text, keyboard)  # Отправляем слова с клавиатурой
        logger.info(f"📚 Отправлены слова пользователю {chat_id}")
        
    except Exception as e:
        logger.error(f"❌ Ошибка отправки слов пользователю {chat_id}: {e}")
        send_message(chat_id, "⚠️ Произошла ошибка при загрузке слов. Попробуйте позже.")

# ===== ОСНОВНОЙ ЦИКЛ =====
def main():
    """Главная функция бота - бесконечный цикл обработки сообщений"""
    logger.info("🤖 Запускаю Engl_Bot...")
    logger.info("✅ Бот готов к работе!")
    
    last_update_id = None  # ID последнего обработанного обновления
    error_count = 0  # Счетчик последовательных ошибок
    max_errors = 10  # Максимальное количество ошибок перед перезапуском
    
    # Бесконечный цикл работы бота
    while True:
        try:
            # Проверяем расписание (напоминания и т.д.)
            schedule.run_pending()
            
            # Получаем обновления от Telegram
            updates = get_updates(last_update_id)
            
            if updates and "result" in updates:  # Если есть новые сообщения
                error_count = 0  # Сбрасываем счетчик ошибок при успешном запросе
                
                # Обрабатываем каждое обновление
                for update in updates["result"]:
                    last_update_id = update["update_id"] + 1  # Обновляем ID для следующего запроса
                    
                    if "message" in update:  # Если это текстовое сообщение
                        message = update["message"]
                        chat_id = message["chat"]["id"]  # ID чата пользователя
                        text = message.get("text", "")  # Текст сообщения
                        user_name = message["chat"].get("first_name", "Студент")  # Имя пользователя
                        
                        logger.info(f"📩 {user_name} ({chat_id}): {text}")  # Логируем входящее сообщение
                        
                        user_data = db.get_user(chat_id)  # Получаем данные пользователя
                        
                        # Обработка различных команд и текстовых сообщений
                        if text == "/start":
                            handle_start(chat_id, user_name)
                        elif text == "🎯 Слова на сегодня":
                            send_daily_words(chat_id, user_data)
                        elif text == "📊 Прогресс":
                            handle_progress(chat_id, user_data)
                        elif text == "🎧 Произношение":
                            handle_pronunciation(chat_id)
                        elif text == "📝 Упражнение":
                            handle_exercise(chat_id, user_data)
                        elif text == "💬 Диалог":
                            handle_dialog(chat_id)
                        elif text == "⚙️ Настройки":
                            handle_settings(chat_id, user_data)
                        elif text and not text.startswith("/"):  # Любой другой текст не команда
                            send_message(chat_id, "Используйте кнопки меню для навигации! 📱")
            
            else:
                # Если нет обновлений, небольшая пауза чтобы не нагружать сервер
                time.sleep(0.5)
                
        except KeyboardInterrupt:
            # Обработка принудительной остановки (Ctrl+C)
            logger.info("🛑 Бот остановлен пользователем")
            db.save_data()  # Сохраняем данные перед выходом
            break
        except Exception as e:
            # Обработка любых других ошибок в основном цикле
            error_count += 1
            logger.error(f"❌ Ошибка в основном цикле (#{error_count}): {e}")
            
            if error_count >= max_errors:
                # Если много ошибок подряд - перезапускаем бота
                logger.critical("🚨 Слишком много ошибок, перезапуск через 60 секунд...")
                time.sleep(60)
                error_count = 0  # Сбрасываем счетчик после перезапуска
            
            time.sleep(5)  # Пауза перед следующей попыткой

# ===== ОБРАБОТЧИКИ КОМАНД =====

def handle_progress(chat_id, user_data):
    """Показывает прогресс пользователя - статистику обучения"""
    words_learned = user_data.get("words_learned", 0)
    exercises_done = user_data.get("exercises_done", 0)
    daily_goal = user_data.get("daily_goal", DAILY_WORDS)
    
    progress_text = f"""
📊 <b>ВАШ ПРОГРЕСС</b>

🎯 <b>Ежедневная цель:</b> {daily_goal} слов
📈 <b>Общая статистика:</b>
• 📚 Слов изучено: <b>{words_learned}</b>
• 📝 Упражнений выполнено: <b>{exercises_done}</b>
• 🏆 Уровень: <b>{user_data.get('level', 'beginner').title()}</b>

💪 <i>Продолжайте в том же духе!</i>
    """
    send_message(chat_id, progress_text)

def handle_pronunciation(chat_id):
    """Отправляет советы по произношению"""
    pronunciation_text = """
🎧 <b>СОВЕТЫ ПО ПРОИЗНОШЕНИЮ</b>

🔊 <b>Практикуйтесь регулярно:</b>
• Слушайте английскую речь
• Повторяйте вслух
• Записывайте себя

💡 <b>Совет:</b> Используйте приложения для распознавания речи для практики!
    """
    send_message(chat_id, pronunciation_text)

def handle_exercise(chat_id, user_data):
    """Начинает упражнение для закрепления слов"""
    words = course.get_daily_words(count=1)  # Берем одно случайное слово
    if words:
        exercise = course.get_exercise(words[0])  # Создаем упражнение для слова
        send_message(chat_id, exercise["question"])  # Отправляем вопрос упражнения
        # TODO: добавить обработку ответов пользователя
    else:
        send_message(chat_id, "Сначала получите слова для изучения! 🎯")

def handle_dialog(chat_id):
    """Отправляет пример диалога для практики"""
    dialog_text = """
💬 <b>МИНИ-ДИАЛОГ</b>

👤: <i>Hello! How are you?</i>
(Привет! Как дела?)

👤: <i>I'm fine, thank you! And you?</i> 
(Хорошо, спасибо! А ты?)

💡 <b>Попробуйте продолжить этот диалог!</b>
    """
    send_message(chat_id, dialog_text)

def handle_settings(chat_id, user_data):
    """Показывает текущие настройки пользователя"""
    settings_text = f"""
⚙️ <b>НАСТРОЙКИ</b>

🎯 Слов в день: <b>{user_data.get('daily_goal', DAILY_WORDS)}</b>
📊 Уровень: <b>{user_data.get('level', 'beginner').title()}</b>

💡 <i>Настройки можно изменить в будущих обновлениях!</i>
    """
    send_message(chat_id, settings_text)

# ===== ТОЧКА ВХОДА =====
if __name__ == "__main__":
    try:
        main()  # Запуск главной функции бота
    except Exception as e:
        # Обработка критических ошибок при запуске
        logger.critical(f"🚨 Критическая ошибка: {e}")
        sys.exit(1)  # Выход с кодом ошибки