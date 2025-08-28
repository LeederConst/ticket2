import os
import io
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import barcode
from barcode.writer import ImageWriter
from database import TicketSystem

# Регистрируем шрифты с поддержкой кириллицы
try:
    pdfmetrics.registerFont(TTFont('Arial', 'C:/Windows/Fonts/arial.ttf'))
    pdfmetrics.registerFont(TTFont('Arial-Bold', 'C:/Windows/Fonts/arialbd.ttf'))
except:
    try:
        pdfmetrics.registerFont(TTFont('Arial', '/usr/share/fonts/truetype/msttcorefonts/arial.ttf'))
        pdfmetrics.registerFont(TTFont('Arial-Bold', '/usr/share/fonts/truetype/msttcorefonts/arialbd.ttf'))
    except:
        print("Предупреждение: Кириллические шрифты не найдены. Текст может отображаться некорректно.")

def generate_ticket_pdf(order_id, output_path=None):
    """Генерация PDF с билетами для заказа"""
    ticket_system = TicketSystem()
    tickets = ticket_system.get_tickets_for_order(order_id)
    
    if not tickets:
        return None

    if output_path is None:
        output_path = f"ticket_{order_id}.pdf"

    # Создаем PDF документ
    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4

    for i, ticket in enumerate(tickets):
        # Добавляем информацию о билете - теперь ожидаем только 9 значений
        event_name, venue, datetime, price, row, seat, customer_name, order_date, barcode_data = ticket

        # Заголовок
        c.setFont("Arial-Bold", 16)
        c.drawString(20 * mm, height - 20 * mm, "Билет на мероприятие")
        
        # Информация о мероприятии
        c.setFont("Arial", 12)
        c.drawString(20 * mm, height - 30 * mm, f"Мероприятие: {event_name}")
        c.drawString(20 * mm, height - 40 * mm, f"Место: {venue}")
        c.drawString(20 * mm, height - 50 * mm, f"Дата и время: {datetime}")
        c.drawString(20 * mm, height - 60 * mm, f"Ряд: {row}, Место: {seat}")
        c.drawString(20 * mm, height - 70 * mm, f"Цена: {price} руб.")
        c.drawString(20 * mm, height - 80 * mm, f"Зритель: {customer_name}")

        # Генерация штрихкода
        barcode_value = barcode_data or f"TICKET{order_id}{row}{seat}"
        barcode_class = barcode.get_barcode_class('code128')
        barcode_image = barcode_class(barcode_value, writer=ImageWriter())
        
        # Сохраняем штрихкод во временный файл
        barcode_buffer = io.BytesIO()
        barcode_image.write(barcode_buffer)
        barcode_buffer.seek(0)
        
        # Добавляем штрихкод в PDF
        barcode_img = ImageReader(barcode_buffer)
        c.drawImage(barcode_img, 20 * mm, height - 110 * mm, width=50 * mm, height=20 * mm)
        
        # Подпись под штрихкодом
        c.setFont("Arial", 10)
        c.drawString(20 * mm, height - 115 * mm, f"Код билета: {barcode_value}")

        # Добавляем новую страницу для следующего билета
        if i < len(tickets) - 1:
            c.showPage()

    c.save()
    return output_path

def send_tickets_by_email(order_id):
    """Отправка билетов по электронной почте через Yandex"""
    ticket_system = TicketSystem()
    tickets = ticket_system.get_tickets_for_order(order_id)
    
    if not tickets:
        return False, "Билеты для данного заказа не найдены"
    
    # Получаем email покупателя из базы данных
    # Вам нужно реализовать этот метод в TicketSystem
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
