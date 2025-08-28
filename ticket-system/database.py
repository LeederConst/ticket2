import sqlite3
from datetime import datetime
from typing import List, Tuple, Optional, Dict
from collections import defaultdict
from werkzeug.security import generate_password_hash, check_password_hash

class TicketSystem:
    def __init__(self, db_name: str = "ticket_system.db"):
        self.db_name = db_name
        self.init_db()

    def init_db(self):
        """Инициализация таблиц базы данных"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            
            # Таблица пользователей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'manager',
                    created_at TEXT NOT NULL
                )
            ''')
            
            # Таблица мероприятий (добавляем user_id для привязки к пользователю)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    venue TEXT NOT NULL,
                    total_seats INTEGER NOT NULL,
                    rows INTEGER NOT NULL,
                    seats_per_row INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id)
                )
            ''')
            
            # Таблица сеансов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id INTEGER NOT NULL,
                    datetime TEXT NOT NULL,
                    price DECIMAL(10,2) NOT NULL,
                    FOREIGN KEY (event_id) REFERENCES events (id)
                )
            ''')
            
            # Таблица мест
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS seats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    row_number INTEGER NOT NULL,
                    seat_number INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'available',
                    FOREIGN KEY (session_id) REFERENCES sessions (id),
                    UNIQUE(session_id, row_number, seat_number)
                )
            ''')
            
            # Таблица заказов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_name TEXT NOT NULL,
                    customer_email TEXT NOT NULL,
                    session_id INTEGER NOT NULL,
                    total_price DECIMAL(10,2) NOT NULL,
                    order_date TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions (id)
                )
            ''')
            
            # Таблица заказанных мест с полем для штрихкода
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS ordered_seats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    seat_id INTEGER NOT NULL,
                    barcode TEXT NOT NULL,
                    FOREIGN KEY (order_id) REFERENCES orders (id),
                    FOREIGN KEY (seat_id) REFERENCES seats (id),
                    UNIQUE(barcode)
                )
            ''')
            
            # Создаем администратора по умолчанию, если нет пользователей
            cursor.execute("SELECT COUNT(*) FROM users")
            if cursor.fetchone()[0] == 0:
                default_password = generate_password_hash("admin123")
                cursor.execute(
                    "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                    ("admin", default_password, "admin", datetime.now().isoformat())
                )
            
     # Проверяем и добавляем отсутствующие столбцы
        cursor.execute("PRAGMA table_info(ordered_seats)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'barcode' not in columns:
            cursor.execute("ALTER TABLE ordered_seats ADD COLUMN barcode TEXT NOT NULL DEFAULT ''")

            conn.commit()

    def get_customer_email_by_order_id(self, order_id):
        # Реализация запроса к базе данных для получения email по order_id
        # Это пример, замените на ваш реальный запрос
        self.cursor.execute("SELECT email FROM orders WHERE id = %s", (order_id,))
        result = self.cursor.fetchone()
        return result[0] if result else None

    # === Аутентификация и пользователи ===
    def create_user(self, username: str, password: str, role: str = "manager") -> bool:
        """Создание нового пользователя"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            try:
                password_hash = generate_password_hash(password)
                cursor.execute(
                    "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                    (username, password_hash, role, datetime.now().isoformat())
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False  # Пользователь уже существует
            except sqlite3.Error:
                return False

    def verify_user(self, username: str, password: str) -> Optional[Tuple]:
        """Проверка учетных данных пользователя"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, username, password_hash, role FROM users WHERE username = ?",
                (username,)
            )
            user = cursor.fetchone()
            
            if user and check_password_hash(user[2], password):
                return user
            return None

    def get_user(self, user_id: int) -> Optional[Tuple]:
        """Получение пользователя по ID"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, username, role, created_at FROM users WHERE id = ?",
                (user_id,)
            )
            return cursor.fetchone()

    def get_all_users(self) -> List[Tuple]:
        """Получение всех пользователей"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, username, role, created_at FROM users ORDER BY created_at DESC")
            return cursor.fetchall()

    def update_user_password(self, user_id: int, new_password: str) -> bool:
        """Обновление пароля пользователя"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            try:
                password_hash = generate_password_hash(new_password)
                cursor.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (password_hash, user_id)
                )
                conn.commit()
                return True
            except sqlite3.Error:
                return False

    def delete_user(self, user_id: int) -> bool:
        """Удаление пользователя"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
                conn.commit()
                return True
            except sqlite3.Error:
                return False

    # === Мероприятия с привязкой к пользователю ===
    def create_event(self, name: str, description: str, venue: str, rows: int, seats_per_row: int, user_id: int) -> int:
        """Создание нового мероприятия с привязкой к пользователю"""
        total_seats = rows * seats_per_row
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO events (name, description, venue, total_seats, rows, seats_per_row, user_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, description, venue, total_seats, rows, seats_per_row, user_id)
            )
            conn.commit()
            return cursor.lastrowid

    def get_events(self, user_id: int = None) -> List[Tuple]:
        """Получение списка мероприятий"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            if user_id:
                # Для менеджера - только его мероприятия
                cursor.execute("SELECT * FROM events WHERE user_id = ?", (user_id,))
            else:
                # Для администратора - все мероприятия
                cursor.execute("SELECT * FROM events")
            return cursor.fetchall()

    def get_event(self, event_id: int, user_id: int = None) -> Optional[Tuple]:
        """Получение мероприятия по ID с проверкой прав доступа"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            if user_id:
                cursor.execute("SELECT * FROM events WHERE id = ? AND user_id = ?", (event_id, user_id))
            else:
                cursor.execute("SELECT * FROM events WHERE id = ?", (event_id,))
            return cursor.fetchone()

    def update_event(self, event_id: int, name: str, description: str, venue: str, rows: int, seats_per_row: int, user_id: int = None) -> bool:
        """Обновление мероприятия с проверкой прав доступа"""
        total_seats = rows * seats_per_row
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            try:
                if user_id:
                    # Для менеджера - проверяем, что мероприятие принадлежит ему
                    cursor.execute(
                        "UPDATE events SET name=?, description=?, venue=?, total_seats=?, rows=?, seats_per_row=? WHERE id=? AND user_id=?",
                        (name, description, venue, total_seats, rows, seats_per_row, event_id, user_id)
                    )
                else:
                    # Для администратора - обновляем без проверки
                    cursor.execute(
                        "UPDATE events SET name=?, description=?, venue=?, total_seats=?, rows=?, seats_per_row=? WHERE id=?",
                        (name, description, venue, total_seats, rows, seats_per_row, event_id)
                    )
                conn.commit()
                return cursor.rowcount > 0
            except sqlite3.Error:
                return False

    def event_has_sessions(self, event_id: int) -> bool:
        """Проверяет, есть ли у мероприятия сеансы"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM sessions WHERE event_id = ?", (event_id,))
            result = cursor.fetchone()
            return result[0] > 0 if result else False

    def delete_event(self, event_id: int, user_id: int = None) -> bool:
        """Удаление мероприятия с проверкой прав доступа"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            try:
                if user_id:
                    # Для менеджера - проверяем, что мероприятие принадлежит ему
                    cursor.execute("DELETE FROM events WHERE id = ? AND user_id = ?", (event_id, user_id))
                else:
                    # Для администратора - удаляем без проверки
                    cursor.execute("DELETE FROM events WHERE id = ?", (event_id,))
                
                conn.commit()
                return cursor.rowcount > 0
            except sqlite3.Error as e:
                print(f"Ошибка при удалении мероприятия: {e}")
                conn.rollback()
                return False

    # === Расписание сеансов ===
    def create_session(self, event_id: int, datetime_str: str, price: float):
        """Создание сеанса для мероприятия"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO sessions (event_id, datetime, price) VALUES (?, ?, ?)",
                (event_id, datetime_str, price)
            )
            session_id = cursor.lastrowid
            
            # Создаем места для этого сеанса
            cursor.execute("SELECT rows, seats_per_row FROM events WHERE id = ?", (event_id,))
            result = cursor.fetchone()
            if result:
                rows, seats_per_row = result
                
                for row in range(1, rows + 1):
                    for seat in range(1, seats_per_row + 1):
                        cursor.execute(
                            "INSERT INTO seats (session_id, row_number, seat_number, status) VALUES (?, ?, ?, ?)",
                            (session_id, row, seat, 'available')
                        )
            
            conn.commit()

    def get_sessions(self, event_id: int) -> List[Tuple]:
        """Получение сеансов для мероприятия"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.id, s.datetime, s.price, 
                       (SELECT COUNT(*) FROM seats WHERE session_id = s.id AND status = 'available') as available_seats
                FROM sessions s 
                WHERE s.event_id = ?
            ''', (event_id,))
            return cursor.fetchall()

    def get_session(self, session_id: int) -> Optional[Tuple]:
        """Получение сеанса по ID"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.id, s.event_id, s.datetime, s.price, e.name, e.rows, e.seats_per_row
                FROM sessions s 
                JOIN events e ON s.event_id = e.id
                WHERE s.id = ?
            ''', (session_id,))
            return cursor.fetchone()

    def get_seats(self, session_id: int) -> List[Tuple]:
        """Получение всех мест для сеанса"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, row_number, seat_number, status 
                FROM seats 
                WHERE session_id = ?
                ORDER BY row_number, seat_number
            ''', (session_id,))
            return cursor.fetchall()

    # === Работа с заказами ===
    def create_order(self, session_id: int, seat_ids: List[int], customer_name: str, customer_email: str) -> Optional[int]:
        """Создание заказа на билеты с выбором мест и генерацией уникальных штрихкодов"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            
            # Проверка доступности выбранных мест
            if not seat_ids:
                return None
                
            placeholders = ','.join('?' * len(seat_ids))
            cursor.execute(f'''
                SELECT COUNT(*) FROM seats 
                WHERE id IN ({placeholders}) AND status != 'available'
            ''', seat_ids)
            
            unavailable_count = cursor.fetchone()[0]
            if unavailable_count > 0:
                return None  # Некоторые места уже заняты
            
            # Получаем цену за билет
            cursor.execute("SELECT price FROM sessions WHERE id = ?", (session_id,))
            result = cursor.fetchone()
            if not result:
                return None
                
            price = result[0]
            total_price = price * len(seat_ids)
            
            # Создание заказа
            cursor.execute(
                "INSERT INTO orders (customer_name, customer_email, session_id, total_price, order_date) VALUES (?, ?, ?, ?, ?)",
                (customer_name, customer_email, session_id, total_price, datetime.now().isoformat())
            )
            order_id = cursor.lastrowid
            
            # Генерация уникальных штрихкодов и резервирование мест
            for seat_id in seat_ids:
                # Генерируем уникальный штрихкод
                barcode_value = f"TICKET{session_id}{seat_id}{order_id}{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                # Резервируем место
                cursor.execute(
                    "UPDATE seats SET status = 'reserved' WHERE id = ?",
                    (seat_id,)
                )
                
                # Связываем место с заказом и сохраняем штрихкод
                cursor.execute(
                    "INSERT INTO ordered_seats (order_id, seat_id, barcode) VALUES (?, ?, ?)",
                    (order_id, seat_id, barcode_value)
                )
            
            conn.commit()
            return order_id

    def get_orders(self, user_id: int = None) -> List[Tuple]:
        """Получение заказов с возможностью фильтрации по пользователю"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            
            if user_id:
                # Для менеджера - только заказы по его мероприятиям
                query = '''
                    SELECT o.id, o.customer_name, o.customer_email, e.name, s.datetime, 
                           (SELECT COUNT(*) FROM ordered_seats WHERE order_id = o.id) as ticket_count,
                           o.total_price, o.order_date
                    FROM orders o
                    JOIN sessions s ON o.session_id = s.id
                    JOIN events e ON s.event_id = e.id
                    WHERE e.user_id = ?
                    ORDER BY o.order_date DESC
                '''
                cursor.execute(query, (user_id,))
            else:
                # Для администратора - все заказы
                query = '''
                    SELECT o.id, o.customer_name, o.customer_email, e.name, s.datetime, 
                           (SELECT COUNT(*) FROM ordered_seats WHERE order_id = o.id) as ticket_count,
                           o.total_price, o.order_date
                    FROM orders o
                    JOIN sessions s ON o.session_id = s.id
                    JOIN events e ON s.event_id = e.id
                    ORDER BY o.order_date DESC
                '''
                cursor.execute(query)
            
            return cursor.fetchall()

    def get_order(self, order_id: int) -> Optional[Tuple]:
        """Получение заказа по ID"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT o.id, o.customer_name, o.customer_email, e.name, s.datetime, 
                       (SELECT COUNT(*) FROM ordered_seats WHERE order_id = o.id) as ticket_count,
                       o.total_price, o.order_date, s.event_id
                FROM orders o
                JOIN sessions s ON o.session_id = s.id
                JOIN events e ON s.event_id = e.id
                WHERE o.id = ?
            ''', (order_id,))
            order = cursor.fetchone()
            
            if order:
                # Получаем информацию о местах
                cursor.execute('''
                    SELECT s.row_number, s.seat_number
                    FROM ordered_seats os
                    JOIN seats s ON os.seat_id = s.id
                    WHERE os.order_id = ?
                ''', (order_id,))
                seats = cursor.fetchall()
                # Возвращаем кортеж с добавленным списком мест
                return order + (seats,)
            
            return None

    # === Отчетность ===
    def get_sales_report(self, start_date: str = None, end_date: str = None, user_id: int = None) -> List[Tuple]:
        """Получение отчета о продажах с возможностью фильтрации по пользователю"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            
            query = '''
                SELECT 
                    e.name,
                    s.datetime,
                    COUNT(o.id) as orders_count,
                    SUM((SELECT COUNT(*) FROM ordered_seats WHERE order_id = o.id)) as tickets_sold,
                    SUM(o.total_price) as total_revenue
                FROM orders o
                JOIN sessions s ON o.session_id = s.id
                JOIN events e ON s.event_id = e.id
            '''
            
            conditions = []
            params = []
            
            # Фильтр по дате
            if start_date and end_date:
                conditions.append("o.order_date BETWEEN ? AND ?")
                params.extend([start_date, end_date])
            
            # Фильтр по пользователю
            if user_id:
                conditions.append("e.user_id = ?")
                params.append(user_id)
            
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            
            query += " GROUP BY s.id ORDER BY s.datetime"
            cursor.execute(query, params)
            return cursor.fetchall()

    def get_dashboard_stats(self, user_id: int = None):
        """Получение статистики для дашборда с возможностью фильтрации по пользователю"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            
            # Общее количество мероприятий
            if user_id:
                cursor.execute("SELECT COUNT(*) FROM events WHERE user_id = ?", (user_id,))
            else:
                cursor.execute("SELECT COUNT(*) FROM events")
            result = cursor.fetchone()
            total_events = result[0] if result and result[0] is not None else 0
            
            # Общее количество заказов
            if user_id:
                cursor.execute('''
                    SELECT COUNT(*) FROM orders o
                    JOIN sessions s ON o.session_id = s.id
                    JOIN events e ON s.event_id = e.id
                    WHERE e.user_id = ?
                ''', (user_id,))
            else:
                cursor.execute("SELECT COUNT(*) FROM orders")
            result = cursor.fetchone()
            total_orders = result[0] if result and result[0] is not None else 0
            
            # Общая выручка
            if user_id:
                cursor.execute('''
                    SELECT COALESCE(SUM(o.total_price), 0) FROM orders o
                    JOIN sessions s ON o.session_id = s.id
                    JOIN events e ON s.event_id = e.id
                    WHERE e.user_id = ?
                ''', (user_id,))
            else:
                cursor.execute("SELECT COALESCE(SUM(total_price), 0) FROM orders")
            result = cursor.fetchone()
            total_revenue = float(result[0]) if result and result[0] is not None else 0.0
            
            # Количество проданных билетов
            if user_id:
                cursor.execute('''
                    SELECT COUNT(*) FROM ordered_seats os
                    JOIN seats s ON os.seat_id = s.id
                    JOIN sessions sess ON s.session_id = sess.id
                    JOIN events e ON sess.event_id = e.id
                    WHERE e.user_id = ?
                ''', (user_id,))
            else:
                cursor.execute("SELECT COUNT(*) FROM ordered_seats")
            result = cursor.fetchone()
            total_tickets = result[0] if result and result[0] is not None else 0
            
            return {
                "total_events": total_events,
                "total_orders": total_orders,
                "total_revenue": total_revenue,
                "total_tickets": total_tickets
            }
    
    def get_tickets_for_order(self, order_id: int) -> List[Tuple]:
        """Получение информации о билетах для заказа"""
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT 
                    e.name, e.venue, s.datetime, s.price,
                    seats.row_number, seats.seat_number,
                    orders.customer_name, orders.order_date,
                    ordered_seats.barcode
                FROM ordered_seats
                JOIN seats ON ordered_seats.seat_id = seats.id
                JOIN orders ON ordered_seats.order_id = orders.id
                JOIN sessions s ON orders.session_id = s.id
                JOIN events e ON s.event_id = e.id
                WHERE orders.id = ?
            ''', (order_id,))
            return cursor.fetchall()