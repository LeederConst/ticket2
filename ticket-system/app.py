import os
import io
import smtplib
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, send_file
from database import TicketSystem
from datetime import datetime, timedelta
import json
from collections import defaultdict
from functools import wraps
import os
from pdf_generator import generate_ticket_pdf

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

# Инициализация системы
ticket_system = TicketSystem()

# Глобальная переменная для хранения статуса отправки email
email_sending_status = {}

# Декоратор для проверки аутентификации
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Пожалуйста, войдите в систему для доступа к этой странице', 'danger')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

# Декоратор для проверки прав администратора
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Пожалуйста, войдите в систему для доступа к этой странице', 'danger')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('У вас нет прав для доступа к этой странице', 'danger')
            return redirect(url_for('admin_dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# Декоратор для проверки прав менеджера
def manager_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Пожалуйста, войдите в систему для доступа к этой странице', 'danger')
            return redirect(url_for('login', next=request.url))
        if session.get('role') not in ['admin', 'manager']:
            flash('У вас нет прав для доступа к этой странице', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# Функция для отправки билетов на email
def send_tickets_by_email(order_id):
    """Отправка билетов по электронной почте через Yandex"""
    ticket_system = TicketSystem()
    tickets = ticket_system.get_tickets_for_order(order_id)
    
    if not tickets:
        return False, "Билеты для данного заказа не найдены"
    
    # Получаем email покупателя из базы данных
    customer_email = ticket_system.get_customer_email(order_id)
    
    if not customer_email:
        return False, "Email покупателя не указан"
    
    # Генерируем PDF с билетами
    pdf_path = generate_ticket_pdf(order_id)
    if not pdf_path:
        return False, "Ошибка при генерации PDF"
    
    try:
        # Настройки SMTP для Yandex 
        smtp_host = 'smtp.yandex.com'
        smtp_port = 465
        smtp_username = 'sellerozon2023@yandex.ru'
        smtp_password = 'tzqngksfevdtxutl'
        smtp_from = 'sellerozon2023@yandex.ru'
        
        # Создаем сообщение
        msg = MIMEMultipart()
        msg['From'] = smtp_from
        msg['To'] = customer_email
        msg['Subject'] = f"Билеты на мероприятие (заказ #{order_id})"
        
        # Текст письма
        body = f"""
        Здравствуйте!
        
        Во вложении вы найдете билеты на мероприятие.
        
        Номер вашего заказа: #{order_id}
        
        При возникновении вопросов обращайтесь в службу поддержки.
        
        С уважением,
        Команда организаторов
        """
        msg.attach(MIMEText(body, 'plain', 'utf-8'))
        
        # Прикрепляем PDF файл
        with open(pdf_path, "rb") as f:
            attach = MIMEApplication(f.read(), _subtype="pdf")
            attach.add_header('Content-Disposition', 'attachment', filename=f"билеты_{order_id}.pdf")
            msg.attach(attach)
        
        # Отправляем письмо через Yandex SMTP
        server = smtplib.SMTP_SSL(smtp_host, smtp_port)
        server.login(smtp_username, smtp_password)
        server.send_message(msg)
        server.quit()
        
        # Удаляем временный файл
        os.remove(pdf_path)
        
        return True, f"Билеты успешно отправлены на email: {customer_email}"
    
    except Exception as e:
        # Удаляем временный файл в случае ошибки
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
        return False, f"Ошибка при отправке email: {str(e)}"

# Добавьте эти функции в ваш основной файл приложения (app.py или аналогичный)
# Рекомендуется разместить их рядом с другими функциями работы с базой данных

def get_order_by_id(order_id):
    """
    Получает детальную информацию о заказе по его ID
    """
    try:
        # Используем ваш класс TicketSystem для подключения к БД
        ticket_system = TicketSystem()
        
        # Используем метод get_order из вашего класса
        order = ticket_system.get_order(order_id)
        
        if order:
            # Преобразуем в кортеж для совместимости с шаблоном
            order_tuple = (
                order[0],  # id
                order[1],  # customer_name
                order[2],  # customer_email
                order[3],  # event_name
                order[4],  # datetime
                order[5],  # ticket_count
                order[6],  # total_price
                order[7],  # order_date
                order[8],  # event_id
                order[9]   # seats
            )
            return order_tuple
        
        return None
        
    except Exception as e:
        print(f"Ошибка при получении данных о заказе: {e}")
        return None

def get_event_manager_id(event_id):
    """
    Получает ID менеджера мероприятия по ID мероприятия
    """
    try:
        ticket_system = TicketSystem()
        
        # Получаем информацию о мероприятии
        event = ticket_system.get_event(event_id)
        
        if event:
            # В вашей структуре мероприятий user_id находится на 7-й позиции (индекс 6)
            return event[6]  # user_id
        
        return None
        
    except Exception as e:
        print(f"Ошибка при получении менеджера мероприятия: {e}")
        return None

# ================== АУТЕНТИФИКАЦИЯ ==================
@app.route('/login', methods=['GET', 'POST'])
def login():
    """Страница входа в систему"""
    # Если пользователь уже авторизован, перенаправляем на главную
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('manager_dashboard'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = ticket_system.verify_user(username, password)
        if user:
            session['user_id'] = user[0]
            session['username'] = user[1]
            session['role'] = user[3]
            flash('Вы успешно вошли в систему!', 'success')
            
            # Перенаправляем на соответствующую панель
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            elif session.get('role') == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('manager_dashboard'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    
    return render_template('auth/login.html')

@app.route('/logout')
def logout():
    """Выход из системы"""
    session.clear()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('index'))

@app.route('/register', methods=['GET', 'POST'])
@admin_required
def register():
    """Страница регистрации новых пользователей"""
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        role = request.form['role']
        
        if password != confirm_password:
            flash('Пароли не совпадают', 'danger')
            return render_template('auth/register.html')
        
        if ticket_system.create_user(username, password, role):
            flash('Пользователь успешно создан!', 'success')
            return redirect(url_for('admin_users'))
        else:
            flash('Не удалось создать пользователя. Возможно, такое имя уже существует.', 'danger')
    
    return render_template('auth/register.html')

# ================== ПУБЛИЧНАЯ ЧАСТЬ ==================
@app.route('/')
def index():
    """Главная страница для клиентов"""
    events = ticket_system.get_events()
    return render_template('public/index.html', events=events)

@app.route('/events')
def public_events():
    """Страница со списком мероприятий для клиентов"""
    events = ticket_system.get_events()
    return render_template('public/events.html', events=events)

@app.route('/events/<int:event_id>')
def public_event_detail(event_id):
    """Страница с деталями мероприятия для клиентов"""
    event = ticket_system.get_event(event_id)
    if not event:
        flash('Мероприятие не найдено', 'danger')
        return redirect(url_for('public_events'))
    
    sessions = ticket_system.get_sessions(event_id)
    return render_template('public/event_detail.html', event=event, sessions=sessions)

@app.route('/sessions/<int:session_id>/select_seats')
def public_select_seats(session_id):
    """Страница выбора мест для клиентов"""
    session_data = ticket_system.get_session(session_id)
    if not session_data:
        flash('Сеанс не найден', 'danger')
        return redirect(url_for('public_events'))
    
    seats = ticket_system.get_seats(session_id)
    
    # Группируем места по рядам
    seats_by_row = defaultdict(list)
    for seat in seats:
        seats_by_row[seat[1]].append(seat)  # seat[1] - это номер ряда
    
    return render_template('public/select_seats.html', session=session_data, seats_by_row=seats_by_row)

@app.route('/sessions/<int:session_id>/create_order', methods=['POST'])
def public_create_order(session_id):
    """Создание заказа на билеты с выбранными местами для клиентов"""
    try:
        # Получаем выбранные места из формы
        seat_ids = request.form.getlist('seat_ids')
        
        # Проверяем, что места выбраны
        if not seat_ids:
            flash('Выберите хотя бы одно место', 'danger')
            return redirect(url_for('public_select_seats', session_id=session_id))
        
        # Преобразуем ID мест в числа
        seat_ids = [int(seat_id) for seat_id in seat_ids]
        
        customer_name = request.form['customer_name']
        customer_email = request.form['customer_email']
        
        order_id = ticket_system.create_order(session_id, seat_ids, customer_name, customer_email)
        if order_id:
            flash('Заказ успешно создан!', 'success')
            return redirect(url_for('public_order_confirmation', order_id=order_id))
        else:
            flash('Некоторые выбранные места уже заняты. Пожалуйста, выберите другие места.', 'danger')
            return redirect(url_for('public_select_seats', session_id=session_id))
    except Exception as e:
        flash(f'Ошибка при создании заказа: {str(e)}', 'danger')
        return redirect(url_for('public_select_seats', session_id=session_id))

@app.route('/orders/<int:order_id>')
def public_order_confirmation(order_id):
    """Подтверждение заказа для клиентов"""
    order = ticket_system.get_order(order_id)
    if not order:
        flash('Заказ не найден', 'danger')
        return redirect(url_for('public_events'))
    
    return render_template('public/order_confirmation.html', order=order)

@app.route('/about')
def about():
    """Страница о нас"""
    return render_template('public/about.html')

@app.route('/contact')
def contact():
    """Страница контактов"""
    return render_template('public/contact.html')

# ================== АДМИНИСТРАТИВНАЯ ЧАСТЬ ==================
@app.route('/admin')
@login_required
def admin_dashboard():
    """Административная панель"""
    if session.get('role') != 'admin':
        return redirect(url_for('manager_dashboard'))
    
    stats = ticket_system.get_dashboard_stats()  # Вся статистика для администратора
    return render_template('admin/dashboard.html', stats=stats)

@app.route('/manager')
@manager_required
def manager_dashboard():
    """Панель управления для менеджера"""
    if session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))
    
    # Получаем статистику только для текущего менеджера
    stats = ticket_system.get_dashboard_stats(session['user_id'])
    events = ticket_system.get_events(session['user_id'])
    return render_template('manager/dashboard.html', events=events, stats=stats)

@app.route('/admin/users')
@admin_required
def admin_users():
    """Управление пользователями (только для администраторов)"""
    users = ticket_system.get_all_users()
    return render_template('admin/users.html', users=users)

@app.route('/admin/events')
@manager_required
def admin_events():
    """Страница со списком мероприятий"""
    if session.get('role') == 'admin':
        events = ticket_system.get_events()  # Все мероприятия для администратора
    else:
        events = ticket_system.get_events(session['user_id'])  # Только свои для менеджера
    
    return render_template('admin/events.html', events=events)

@app.route('/admin/events/<int:event_id>')
@manager_required
def admin_event_detail(event_id):
    """Страница с деталями мероприятия"""
    if session.get('role') == 'admin':
        event = ticket_system.get_event(event_id)  # Администратор может смотреть любое мероприятие
    else:
        event = ticket_system.get_event(event_id, session['user_id'])  # Менеджер только свои
    
    if not event:
        flash('Мероприятие не найдено или у вас нет прав для его просмотра', 'danger')
        return redirect(url_for('admin_events'))
    
    sessions = ticket_system.get_sessions(event_id)
    return render_template('admin/event_detail.html', event=event, sessions=sessions)

@app.route('/admin/create_event', methods=['GET', 'POST'])
@manager_required
def admin_create_event():
    """Создание нового мероприятия"""
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        venue = request.form['venue']
        rows = int(request.form['rows'])
        seats_per_row = int(request.form['seats_per_row'])
        
        try:
            # Привязываем мероприятие к текущему пользователю
            event_id = ticket_system.create_event(name, description, venue, rows, seats_per_row, session['user_id'])
            flash('Мероприятие успешно создано!', 'success')
            return redirect(url_for('admin_event_detail', event_id=event_id))
        except Exception as e:
            flash(f'Ошибка при создании мероприятия: {str(e)}', 'danger')
    
    return render_template('admin/create_event.html')

@app.route('/admin/events/<int:event_id>/edit', methods=['GET', 'POST'])
@manager_required
def admin_edit_event(event_id):
    """Редактирование мероприятия"""
    if session.get('role') == 'admin':
        event = ticket_system.get_event(event_id)
    else:
        event = ticket_system.get_event(event_id, session['user_id'])
    
    if not event:
        flash('Мероприятие не найдено или у вас нет прав для его редактирования', 'danger')
        return redirect(url_for('admin_events'))
    
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        venue = request.form['venue']
        rows = int(request.form['rows'])
        seats_per_row = int(request.form['seats_per_row'])
        
        try:
            if session.get('role') == 'admin':
                success = ticket_system.update_event(event_id, name, description, venue, rows, seats_per_row)
            else:
                success = ticket_system.update_event(event_id, name, description, venue, rows, seats_per_row, session['user_id'])
            
            if success:
                flash('Мероприятие успешно обновлено!', 'success')
                return redirect(url_for('admin_event_detail', event_id=event_id))
            else:
                flash('Ошибка при обновлении мероприятия', 'danger')
        except Exception as e:
            flash(f'Ошибка при обновлении мероприятия: {str(e)}', 'danger')
    
    return render_template('admin/edit_event.html', event=event)

@app.route('/admin/events/<int:event_id>/delete', methods=['POST'])
@manager_required
def admin_delete_event(event_id):
    """Удаление мероприятия"""
    try:
        if session.get('role') == 'admin':
            success = ticket_system.delete_event(event_id)
        else:
            success = ticket_system.delete_event(event_id, session['user_id'])
        
        if success:
            flash('Мероприятие успешно удалено!', 'success')
        else:
            flash('Ошибка при удалении мероприятия или у вас нет прав для его удаления', 'danger')
        return redirect(url_for('admin_events'))
    except Exception as e:
        flash(f'Ошибка при удалении мероприятия: {str(e)}', 'danger')
        return redirect(url_for('admin_events'))

@app.route('/admin/events/<int:event_id>/create_session', methods=['GET', 'POST'])
@manager_required
def admin_create_session(event_id):
    """Создание сеанса для мероприятия (админка)"""
    if session.get('role') == 'admin':
        event = ticket_system.get_event(event_id)
    else:
        event = ticket_system.get_event(event_id, session['user_id'])
        
    if not event:
        flash('Мероприятие не найдено или у вас нет прав для создания сеанса', 'danger')
        return redirect(url_for('admin_events'))
    
    if request.method == 'POST':
        datetime_str = request.form['datetime']
        price = float(request.form['price'])
        
        try:
            ticket_system.create_session(event_id, datetime_str, price)
            flash('Сеанс успешно создан!', 'success')
            return redirect(url_for('admin_event_detail', event_id=event_id))
        except Exception as e:
            flash(f'Ошибка при создании сеанса: {str(e)}', 'danger')
    
    return render_template('admin/create_session.html', event=event)

@app.route('/admin/sessions/<int:session_id>/select_seats')
@manager_required
def admin_select_seats(session_id):
    """Страница выбора мест (админка)"""
    session_data = ticket_system.get_session(session_id)
    if not session_data:
        flash('Сеанс не найден', 'danger')
        return redirect(url_for('admin_events'))
    
    seats = ticket_system.get_seats(session_id)
    
    # Группируем места по рядам
    seats_by_row = defaultdict(list)
    for seat in seats:
        seats_by_row[seat[1]].append(seat)  # seat[1] - это номер ряда
    
    return render_template('admin/select_seats.html', session=session_data, seats_by_row=seats_by_row)

@app.route('/admin/sessions/<int:session_id>/create_order', methods=['POST'])
@manager_required
def admin_create_order(session_id):
    """Создание заказа на билеты с выбранными местами (админка)"""
    try:
        # Получаем выбранные места из формы
        seat_ids = request.form.getlist('seat_ids')
        
        # Проверяем, что места выбраны
        if not seat_ids:
            flash('Выберите хотя бы одно место', 'danger')
            return redirect(url_for('admin_select_seats', session_id=session_id))
        
        # Преобразуем ID мест в числа
        seat_ids = [int(seat_id) for seat_id in seat_ids]
        
        customer_name = request.form['customer_name']
        customer_email = request.form['customer_email']
        
        order_id = ticket_system.create_order(session_id, seat_ids, customer_name, customer_email)
        if order_id:
            flash('Заказ успешно создан!', 'success')
            return redirect(url_for('admin_order_confirmation', order_id=order_id))
        else:
            flash('Некоторые выбранные места уже заняты. Пожалуйста, выберите другие места.', 'danger')
            return redirect(url_for('admin_select_seats', session_id=session_id))
    except Exception as e:
        flash(f'Ошибка при создании заказа: {str(e)}', 'danger')
        return redirect(url_for('admin_select_seats', session_id=session_id))

@app.route('/admin/orders/<int:order_id>')
@manager_required
def admin_order_confirmation(order_id):
    """Подтверждение заказа (админка)"""
    order = ticket_system.get_order(order_id)
    if not order:
        flash('Заказ не найден', 'danger')
        return redirect(url_for('admin_events'))
    
    return render_template('admin/order_confirmation.html', order=order)

@app.route('/admin/orders')
@manager_required
def admin_orders():
    """Список заказов"""
    if session.get('role') == 'admin':
        orders = ticket_system.get_orders()  # Все заказы для администратора
    else:
        orders = ticket_system.get_orders(session['user_id'])  # Только заказы по мероприятиям менеджера
    
    return render_template('admin/orders.html', orders=orders)

@app.route('/admin/reports')
@manager_required
def admin_reports():
    """Отчеты по продажам"""
    # Получаем параметры фильтрации
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    # Если даты не указаны, используем текущий месяц
    if not start_date or not end_date:
        today = datetime.now()
        start_date = today.replace(day=1).strftime('%Y-%m-%d')
        next_month = today.replace(day=28) + timedelta(days=4)
        end_date = next_month.replace(day=1) - timedelta(days=1)
        end_date = end_date.strftime('%Y-%m-%d')
    
    if session.get('role') == 'admin':
        report = ticket_system.get_sales_report(start_date, end_date)  # Все отчеты для администратора
    else:
        report = ticket_system.get_sales_report(start_date, end_date, session['user_id'])  # Только отчеты по мероприятиям менеджера
    
    # Подсчет итогов
    total_orders = sum(row[2] for row in report) if report else 0
    total_tickets = sum(row[3] for row in report) if report else 0
    total_revenue = sum(row[4] for row in report) if report else 0
    
    return render_template('admin/reports.html', 
                          report=report, 
                          start_date=start_date, 
                          end_date=end_date,
                          total_orders=total_orders,
                          total_tickets=total_tickets,
                          total_revenue=total_revenue)

@app.route('/admin/users/<int:user_id>/delete', methods=['POST'])
@admin_required
def admin_delete_user(user_id):
    """Удаление пользователя"""
    try:
        if user_id == session.get('user_id'):
            flash('Вы не можете удалить себя', 'danger')
            return redirect(url_for('admin_users'))
        
        if ticket_system.delete_user(user_id):
            flash('Пользователь успешно удален!', 'success')
        else:
            flash('Ошибка при удалении пользователя', 'danger')
        return redirect(url_for('admin_users'))
    except Exception as e:
        flash(f'Ошибка при удалении пользователя: {str(e)}', 'danger')
        return redirect(url_for('admin_users'))

@app.route('/admin/users/<int:user_id>/change_password', methods=['GET', 'POST'])
@admin_required
def admin_change_password(user_id):
    """Изменение пароля пользователя"""
    user = ticket_system.get_user(user_id)
    if not user:
        flash('Пользователь не найден', 'danger')
        return redirect(url_for('admin_users'))
    
    if request.method == 'POST':
        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']
        
        if new_password != confirm_password:
            flash('Пароли не совпадают', 'danger')
            return render_template('admin/change_password.html', user=user)
        
        if ticket_system.update_user_password(user_id, new_password):
            flash('Пароль успешно изменен!', 'success')
            return redirect(url_for('admin_users'))
        else:
            flash('Ошибка при изменении пароля', 'danger')
    
    return render_template('admin/change_password.html', user=user)

@app.route('/order/<int:order_id>/download_ticket')
def download_ticket(order_id):
    """Скачивание PDF с билетами"""
    pdf_path = generate_ticket_pdf(order_id)
    if pdf_path and os.path.exists(pdf_path):
        return send_file(pdf_path, as_attachment=True, download_name=f'билеты_{order_id}.pdf')
    else:
        flash('Билеты не найдены', 'danger')
        return redirect(url_for('public_order_confirmation', order_id=order_id))

@app.route('/admin/sessions/<int:session_id>/export_barcodes')
@admin_required
def admin_export_barcodes(session_id):
    """Экспорт штрихкодов для сеанса"""
    # Получаем информацию о местах и билетах для сеанса
    seats = ticket_system.get_seats(session_id)
    
    # Создаем CSV файл
    import csv
    from io import StringIO
    from flask import Response

    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(['Ряд', 'Место', 'Статус', 'Штрихкод'])
    
    for seat in seats:
        writer.writerow([seat[1], seat[2], seat[3], f"TICKET{session_id}{seat[1]}{seat[2]}"])
    
    output = si.getvalue()
    si.close()

    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-disposition": f"attachment; filename=barcodes_session_{session_id}.csv"}
    )

@app.route('/send_tickets/<int:order_id>')
def send_tickets(order_id):
    success, message = send_tickets_by_email(order_id)
    if success:
        return jsonify({"status": "success", "message": message})
    else:
        return jsonify({"status": "error", "message": message}), 500

@app.route('/admin/orders/<int:order_id>/send_tickets_email', methods=['POST'])
@manager_required
def admin_send_tickets_email(order_id):
    """Отправка билетов на email из админки"""
    # Создаем отдельный поток для отправки email, чтобы не блокировать интерфейс
    def send_email_thread(order_id):
        try:
            success, message = send_tickets_by_email(order_id)
            email_sending_status[order_id] = {'success': success, 'message': message}
        except Exception as e:
            email_sending_status[order_id] = {'success': False, 'message': f'Ошибка: {str(e)}'}
    
    # Запускаем отправку в отдельном потоке
    thread = threading.Thread(target=send_email_thread, args=(order_id,))
    thread.start()
    
    flash('Отправка билетов на email началась. Это может занять несколько секунд.')
    return redirect(url_for('admin_order_confirmation', order_id=order_id))

@app.route('/admin/order/<int:order_id>')
@admin_required
def admin_order_detail(order_id):
    # Получение информации о заказе из БД
    order = get_order_by_id(order_id)
    
    if not order:
        flash('Заказ не найден', 'danger')
        return redirect(url_for('admin_orders'))
    
    # Проверка прав доступа для менеджера
    if session.get('role') == 'manager':
        event_manager_id = get_event_manager_id(order[8])  # event_id находится на 8-й позиции
        if event_manager_id != session.get('user_id'):
            flash('Доступ запрещен', 'danger')
            return redirect(url_for('admin_orders'))
    
    return render_template('admin/order_detail.html', order=order)

if __name__ == '__main__':
    app.run(debug=True)