#! /usr/bin/env python3
import json
import math
import os
import re
import smtplib
import ssl
import textwrap
import csv
from datetime import date, datetime, timedelta
from email.message import EmailMessage

INVOICE_DUE_DATE = 30
FILE_NAME = "accounting.json"
VAT_RATE = 20.0
EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}"
)




def get_valid_email(prompt):
    while True:
        email = input(prompt).strip()
        local_part = email.partition("@")[0]
        if (
            len(email) <= 254
            and len(local_part) <= 64
            and EMAIL_PATTERN.fullmatch(email)
        ):
            return email
        print("Please enter a valid email address.")

# - VAT calculations and reports
def total_received_vat(data):
    total_vat = 0.0
    for income in data.get("income", []):
        if isinstance(income, dict):
            vat_amount = income.get("vat_amount")
            if isinstance(vat_amount, (int, float)) and math.isfinite(vat_amount):
                total_vat += vat_amount
    return round(total_vat, 2)

def total_paid_vat(data):
    total_vat = 0.0
    for expense in data.get("expenses", []):
        if isinstance(expense, dict):
            vat_amount = expense.get("vat_amount")
            if isinstance(vat_amount, (int, float)) and math.isfinite(vat_amount):
                total_vat += vat_amount
    return round(total_vat, 2)

def export_to_csv(data, filename):
    def total_amount(entries):
        return round(sum(
            entry["amount"]
            for entry in entries
            if isinstance(entry, dict)
            and isinstance(entry.get("amount"), (int, float))
            and not isinstance(entry.get("amount"), bool)
            and math.isfinite(entry["amount"])
        ), 2)

    total_income = total_amount(data.get("income", []))
    total_expenses = total_amount(data.get("expenses", []))

    with open(filename, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["Type", "Title", "Amount", "Net Amount", "VAT Amount", "Category", "Date"])
        for income in data.get("income", []):
            if isinstance(income, dict):
                writer.writerow([
                    "Income",
                    income.get("title", ""),
                    income.get("amount", 0.0),
                    income.get("net_amount", 0.0),
                    income.get("vat_amount", 0.0),
                    income.get("category", ""),
                    income.get("date", "")
                ])
        for expense in data.get("expenses", []):
            if isinstance(expense, dict):
                writer.writerow([
                    "Expense",
                    expense.get("title", ""),
                    expense.get("amount", 0.0),
                    expense.get("net_amount", 0.0),
                    expense.get("vat_amount", 0.0),
                    expense.get("category", ""),
                    expense.get("date", "")
                ])
        writer.writerow([])
        writer.writerow(["Summary", "Total Income", total_income])
        writer.writerow(["Summary", "Total Expenses", total_expenses])
        writer.writerow(["Summary", "Current Balance", round(total_income - total_expenses, 2)])
    print("Data exported to CSV.")


def calculate_vat(gross_amount, vat_rate=VAT_RATE):
    if not math.isfinite(gross_amount) or gross_amount <= 0:
        raise ValueError("Gross amount must be greater than zero.")
    if not math.isfinite(vat_rate) or vat_rate < 0:
        raise ValueError("VAT rate must be zero or greater.")

    gross_amount = round(gross_amount, 2)
    net_amount = round(gross_amount / (1 + vat_rate / 100), 2)
    vat_amount = round(gross_amount - net_amount, 2)
    return net_amount, vat_amount, gross_amount

# Small Business Accounting System
def load_data():
    if not os.path.exists(FILE_NAME):
        data = {
            "income": [],
            "expenses": [],
            "customers": [],
            "suppliers": [],
            "received_invoices": [],
            "generated_invoices": [],
            "received_receipts": [],
            "generated_receipts": []
        }
        save_accounts(data)
        return data

    try:
        with open(FILE_NAME, "r", encoding="utf-8") as file:
            data = json.load(file)

        migrated = isinstance(data, list) and not data
        if migrated:
            data = {}
        if not isinstance(data, dict):
            raise ValueError("Accounting data must be a JSON object.")
        data.setdefault("income", [])
        data.setdefault("expenses", [])
        data.setdefault("customers", [])
        data.setdefault("suppliers", [])
        received_invoices_added = "received_invoices" not in data
        data.setdefault("received_invoices", [])
        generated_invoices_added = "generated_invoices" not in data
        data.setdefault("generated_invoices", [])
        if (not isinstance(data["income"], list)
                or not isinstance(data["expenses"], list)
                or not isinstance(data["customers"], list)
                or not isinstance(data["suppliers"], list)
                or not isinstance(data["received_invoices"], list)
                or not isinstance(data["generated_invoices"], list)):
            raise ValueError(
                "Income, expenses, customers, suppliers, and received "
                "and generated invoices must be JSON lists."
            )

        if migrated or received_invoices_added or generated_invoices_added:
            save_accounts(data)
        return data

    except (json.JSONDecodeError, OSError, ValueError) as error:
        print(f"Error reading accounting file: {error}")
        print("Please check accounting.json before continuing.")
        raise


def save_accounts(data):
    with open(FILE_NAME, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


# - Income and expenditure
def add_income(data):
    title = input("Enter income title: ").strip()
    try:
        amount = float(input("Enter income amount: "))
    except ValueError:
        print("Amount must be a valid number. Income not added.")
        return
    if not math.isfinite(amount) or amount <= 0:
        print("Amount must be greater than zero. Income not added.")
        return

    category = input("Enter income category: ").strip()

    income = {
        "title": title,
        "amount": amount,
        "category": category,
        "date": date.today().strftime("%Y-%m"),
    }
    data["income"].append(income)
    save_accounts(data)

    print("Income added successfully!")


def add_expense(data):
    title = input("Enter expense title: ").strip()
    try:
        amount = float(input("Enter expense amount: "))
    except ValueError:
        print("Amount must be a valid number. Expense not added.")
        return
    if not math.isfinite(amount) or amount <= 0:
        print("Amount must be greater than zero. Expense not added.")
        return

    category = input("Enter expense category: ").strip()

    expense = {
        "title": title,
        "amount": amount,
        "category": category,
        "date": date.today().strftime("%Y-%m"),
    }
    data["expenses"].append(expense)
    save_accounts(data)

    print("Expense added successfully!")

# - Customer and supplier accounts
def add_customer(data):
    name = input("Enter customer name: ").strip()
#    contact = input("Enter customer contact information: ").strip()
    street_address = input("Enter customer first line of address: ").strip()
    street_address2 = input("Enter customer second line of address (optional): ").strip()
    city = input("Enter customer city: ").strip()
    postal_code = input("Enter customer postal code: ").strip()
    email_invoice = get_valid_email("Enter customer email address for invoices: ")
    contact = f"{street_address}, {street_address2}, {city}, {postal_code}"

    customer = {
        "name": name,
        "contact": contact,
        "email_invoice": email_invoice,
    }
    data["customers"].append(customer)
    save_accounts(data)

    print("Customer added successfully!")

def view_customers(data):
    customers = data.get("customers", [])
    if not customers:
        print("No customers are available.")
        return

    print("Customers:")
    for index, customer in enumerate(customers, start=1):
        print(f"{index}. {customer['name']} - {customer.get('contact', '')} - {customer.get('email_invoice', '')}")

def delete_customer(data):
    customers = data.get("customers", [])
    if not customers:
        print("No customers are available to delete.")
        return

    print("Select a customer to delete:")
    for index, customer in enumerate(customers, start=1):
        print(f"{index}. {customer['name']}")

    try:
        selection = int(input("Enter customer number: "))
    except ValueError:
        print("Customer selection must be a number. No customer deleted.")
        return
    if not 1 <= selection <= len(customers):
        print("Customer selection is out of range. No customer deleted.")
        return

    deleted_customer = customers.pop(selection - 1)
    save_accounts(data)
    print(f"Customer '{deleted_customer['name']}' deleted successfully.")   

def add_supplier(data):
    name = input("Enter supplier name: ").strip()
    street_address = input("Enter supplier first line of address: ").strip()
    street_address2 = input("Enter supplier second line of address (optional): ").strip()
    city = input("Enter supplier city: ").strip()
    postal_code = input("Enter supplier postal code: ").strip()
    email_address = get_valid_email("Enter supplier email address: ")
    contact = f"{street_address}, {street_address2}, {city}, {postal_code}"

    supplier = {
        "name": name,
        "contact": contact,
        "email_address": email_address,
    }
    data["suppliers"].append(supplier)
    save_accounts(data)

    print("Supplier added successfully!")

def view_suppliers(data):
    suppliers = data.get("suppliers", [])
    if not suppliers:
        print("No suppliers are available.")
        return

    print("Suppliers:")
    for index, supplier in enumerate(suppliers, start=1):
        print(f"{index}. {supplier['name']} - {supplier.get('contact', '')} - {supplier.get('email_address', '')}")

def delete_supplier(data):
    suppliers = data.get("suppliers", [])
    if not suppliers:
        print("No suppliers are available to delete.")
        return

    print("Select a supplier to delete:")
    for index, supplier in enumerate(suppliers, start=1):
        print(f"{index}. {supplier['name']}")

    try:
        selection = int(input("Enter supplier number: "))
    except ValueError:
        print("Supplier selection must be a number. No supplier deleted.")
        return
    if not 1 <= selection <= len(suppliers):
        print("Supplier selection is out of range. No supplier deleted.")
        return

    deleted_supplier = suppliers.pop(selection - 1)
    save_accounts(data)
    print(f"Supplier '{deleted_supplier['name']}' deleted successfully.")

# - Invoices and receipts
def send_invoice_email(
    recipient, invoice_path, invoice_number, bcc=None, reminder_due_date=None
):
    smtp_username = os.environ.get("SMTP_USERNAME", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "")

    if not smtp_username or not smtp_password:
        raise ValueError("Email credentials are not configured.")

    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    try:
        smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    except ValueError as error:
        raise ValueError("SMTP_PORT must be a valid port number.") from error
    if not 1 <= smtp_port <= 65535:
        raise ValueError("SMTP_PORT must be between 1 and 65535.")

    message = EmailMessage()
    if reminder_due_date is None:
        message["Subject"] = f"Invoice {invoice_number}"
        message.set_content(f"Please find invoice {invoice_number} attached.")
    else:
        message["Subject"] = f"Reminder: Invoice {invoice_number} due soon"
        message.set_content(
            f"This is a reminder that invoice {invoice_number} is due "
            f"on {reminder_due_date.strftime('%Y-%m-%d')}. "
            "Please find the invoice attached."
        )
    message["From"] = os.environ.get("SMTP_FROM", smtp_username).strip() or smtp_username
    message["To"] = recipient
    if bcc:
        message["Bcc"] = bcc
    with open(invoice_path, "rb") as invoice_file:
        message.add_attachment(
            invoice_file.read(),
            maintype="application",
            subtype="pdf",
            filename=os.path.basename(invoice_path),
        )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.ehlo()
        server.starttls(context=ssl.create_default_context())
        server.ehlo()
        server.login(smtp_username, smtp_password)
        server.send_message(message)

def invoice_reminder_email(data):
    today = date.today()
    customers = data.get("customers", [])
    for invoice in data.get("generated_invoices", []):
        if not isinstance(invoice, dict) or invoice.get("reminder_sent"):
            continue

        due_date_value = invoice.get("due_date")
        if not due_date_value:
            invoice_date_value = invoice.get("invoice_date")
            if not isinstance(invoice_date_value, str):
                continue
            try:
                due_date = date.fromisoformat(invoice_date_value) + timedelta(
                    days=INVOICE_DUE_DATE
                )
            except ValueError:
                continue
        else:
            try:
                due_date = date.fromisoformat(due_date_value)
            except (TypeError, ValueError):
                continue

        if due_date - today != timedelta(days=2):
            continue

        recipient = invoice.get("customer_email")
        if not isinstance(recipient, str) or not recipient.strip():
            recipient = next(
                (
                    customer.get("email_invoice")
                    for customer in customers
                    if isinstance(customer, dict)
                    and customer.get("name") == invoice.get("customer")
                    and isinstance(customer.get("email_invoice"), str)
                    and customer["email_invoice"].strip()
                ),
                None,
            )
        if not isinstance(recipient, str) or not recipient.strip():
            print(
                f"Reminder for invoice {invoice.get('invoice_number', '')} "
                "skipped: no customer email address found."
            )
            continue

        invoice_number = invoice.get("invoice_number")
        invoice_path = invoice.get("pdf_path")
        if not isinstance(invoice_number, str) or not isinstance(invoice_path, str):
            print("Invoice reminder skipped: invoice number or PDF path is missing.")
            continue

        bcc = os.environ.get("SMTP_BCC", "").strip()
        if not bcc:
            bcc = os.environ.get("SMTP_USERNAME", "").strip()
        try:
            send_invoice_email(
                recipient.strip(),
                invoice_path,
                invoice_number,
                bcc=bcc,
                reminder_due_date=due_date,
            )
        except (OSError, ValueError, smtplib.SMTPException) as error:
            print(f"Reminder for invoice {invoice_number} could not be sent: {error}")
            continue

        invoice["reminder_sent"] = True
        save_accounts(data)
        print(f"Payment reminder emailed for invoice {invoice_number}.")


def invoice_payment_check(data):
    today = date.today()
    for invoice in data.get("generated_invoices", []):
        if not isinstance(invoice, dict) or invoice.get("status") == "paid":
            continue

        due_date_value = invoice.get("due_date")
        if not due_date_value:
            invoice_date_value = invoice.get("invoice_date")
            if not isinstance(invoice_date_value, str):
                continue
            try:
                due_date = date.fromisoformat(invoice_date_value) + timedelta(
                    days=INVOICE_DUE_DATE
                )
            except ValueError:
                continue
        else:
            try:
                due_date = date.fromisoformat(due_date_value)
            except (TypeError, ValueError):
                continue

        if due_date > today:
            continue

        invoice_number = invoice.get("invoice_number")
        if not isinstance(invoice_number, str) or not invoice_number.strip():
            print("Payment check skipped: invoice number is missing.")
            continue

        answer = input(
            f"Invoice {invoice_number} for {invoice.get('customer', 'customer')} "
            f"was due on {due_date.isoformat()}. Has it been paid? (yes/no): "
        ).strip().lower()
        if answer not in {"y", "yes"}:
            if answer not in {"n", "no"}:
                print("Please answer yes or no; invoice was left unpaid.")
            continue

        gross_amount = invoice.get("gross_amount", invoice.get("amount"))
        net_amount = invoice.get("net_amount")
        vat_amount = invoice.get("vat_amount")
        vat_rate = invoice.get("vat_rate", VAT_RATE)
        amounts = (gross_amount, net_amount, vat_amount)
        if any(
            not isinstance(amount, (int, float))
            or isinstance(amount, bool)
            or not math.isfinite(amount)
            for amount in amounts
        ) or gross_amount <= 0 or net_amount < 0 or vat_amount < 0:
            print(
                f"Payment for invoice {invoice_number} could not be recorded: "
                "invoice amounts are invalid."
            )
            continue
        if (
            not isinstance(vat_rate, (int, float))
            or isinstance(vat_rate, bool)
            or not math.isfinite(vat_rate)
            or vat_rate < 0
        ):
            print(
                f"Payment for invoice {invoice_number} could not be recorded: "
                "invoice VAT rate is invalid."
            )
            continue

        receipt_number = datetime.now().strftime("%Y%m%d%H%M%S%f")
        paid_date = today.isoformat()
        customer = invoice.get("customer", "")
        customer_contact = invoice.get("customer_contact", "")
        description = invoice.get("description", "")
        lines = [
            "RECEIPT OF PAYMENT",
            f"Receipt number: {receipt_number}",
            f"Receipt date: {paid_date}",
            f"Invoice number: {invoice_number}",
            "",
            "Received from:",
            f"Customer: {customer}",
            f"Contact: {customer_contact}",
            "",
            "Description",
            description,
            "",
            f"Amount received: {gross_amount:,.2f} (including VAT)",
            f"VAT ({vat_rate:g}%): {vat_amount:,.2f}",
            f"Net amount: {net_amount:,.2f} (excluding VAT)",
        ]
        wrapped_lines = [
            line
            for text in lines
            for line in (textwrap.wrap(str(text), width=78) or [""])
        ]
        output_path = f"receipt-{receipt_number}.pdf"
        try:
            _write_invoice_pdf(output_path, wrapped_lines)
        except OSError as error:
            print(
                f"Payment for invoice {invoice_number} could not be recorded: "
                f"receipt PDF could not be written: {error}"
            )
            continue

        receipt = {
            "receipt_number": receipt_number,
            "receipt_date": paid_date,
            "invoice_number": invoice_number,
            "customer": customer,
            "customer_contact": customer_contact,
            "description": description,
            "amount": gross_amount,
            "net_amount": net_amount,
            "vat_amount": vat_amount,
            "gross_amount": gross_amount,
            "vat_rate": vat_rate,
            "pdf_path": output_path,
        }
        data.setdefault("generated_receipts", []).append(receipt)
        data.setdefault("income", []).append({
            "title": description,
            "amount": gross_amount,
            "net_amount": net_amount,
            "vat_amount": vat_amount,
            "category": "Customer receipt",
            "date": today.strftime("%Y-%m"),
        })
        invoice["status"] = "paid"
        invoice["paid_date"] = paid_date
        invoice["receipt_number"] = receipt_number
        save_accounts(data)
        print(f"Invoice {invoice_number} marked as paid; receipt generated: {output_path}")


def generate_invoice(data):
    customers = [
        customer
        for customer in data.get("customers", [])
        if isinstance(customer, dict) and str(customer.get("name", "")).strip()
    ]
    if not customers:
        print("No customers are available. Add a customer before generating an invoice.")
        return

    print("Select a customer:")
    for index, customer in enumerate(customers, start=1):
        print(f"{index}. {customer['name']}")

    try:
        selection = int(input("Enter customer number: "))
    except ValueError:
        print("Customer selection must be a number. Invoice not generated.")
        return
    if not 1 <= selection <= len(customers):
        print("Customer selection is out of range. Invoice not generated.")
        return
    customer = customers[selection - 1]

    description = input("Enter invoice item or service: ").strip()
    if not description:
        print("Description cannot be empty. Invoice not generated.")
        return
    try:
        gross_amount = float(input("Enter gross invoice amount (including VAT): "))
    except ValueError:
        print("Amount must be a valid number. Invoice not generated.")
        return
    if not math.isfinite(gross_amount) or gross_amount <= 0:
        print("Amount must be greater than zero. Invoice not generated.")
        return
    net_amount, vat_amount, gross_amount = calculate_vat(gross_amount)
    date_generated = date.today()
    due_date = date_generated + timedelta(days=INVOICE_DUE_DATE)
    invoice_number = datetime.now().strftime("%Y%m%d%H%M%S%f")
    invoice_date = date.today().strftime("%Y-%m-%d")
    lines = [
        "INVOICE",
        f"Invoice number: {invoice_number}",
        f"Invoice date: {invoice_date}",
        "",
        "Bill to:",
        f"Customer: {customer['name']}",
        f"Contact: {customer.get('contact', '')}",
        "",
        "Description",
        description,
        "",
        f"Amount due: {gross_amount:,.2f} (including VAT)",
        f"VAT ({VAT_RATE:g}%): {vat_amount:,.2f}",
        f"Net amount: {net_amount:,.2f} (excluding VAT)",
        f"Payment due by: {due_date.strftime('%Y-%m-%d')}",
    ]
    wrapped_lines = [
        line
        for text in lines
        for line in (textwrap.wrap(str(text), width=78) or [""])
    ]
    output_path = f"invoice-{invoice_number}.pdf"
    try:
        _write_invoice_pdf(output_path, wrapped_lines)
    except OSError as error:
        print(f"Could not write invoice PDF: {error}")
        return

    generated_invoice = {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "customer": customer["name"],
        "customer_contact": customer.get("contact", ""),
        "description": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "gross_amount": gross_amount,
        "vat_rate": VAT_RATE,
        "pdf_path": output_path,
        "due_date": due_date.strftime("%Y-%m-%d"),
        "customer_email": customer.get("email_invoice", ""),
    }
    
    data.setdefault("generated_invoices", [])
    data["generated_invoices"].append(generated_invoice)
    save_accounts(data)

    print(f"Invoice generated: {output_path}")
    email_address = customer.get("email_invoice")
    if isinstance(email_address, str) and email_address.strip():
        try:
            send_invoice_email(email_address.strip(), output_path, invoice_number)
        except (OSError, ValueError, smtplib.SMTPException) as error:
            print(f"Invoice was generated, but email could not be sent: {error}")
        else:
            print(f"Invoice emailed to {email_address.strip()}.")
    else:
        print("No customer email address found; invoice email skipped.")


def _write_invoice_pdf(path, lines):
    page_lines = [lines[index:index + 38] for index in range(0, len(lines), 38)]
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    page_ids = []
    for page_number, page in enumerate(page_lines):
        page_id = 4 + page_number * 2
        content_id = page_id + 1
        page_ids.append(page_id)
        commands = ["BT", "/F1 12 Tf", "54 740 Td"]
        for line_number, line in enumerate(page):
            if line_number:
                commands.append("0 -18 Td")
            pdf_text = line.encode("cp1252", errors="replace").decode("cp1252")
            escaped_text = pdf_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            commands.append(f"({escaped_text}) Tj")
        commands.append("ET")
        content = ("\n".join(commands) + "\n").encode("cp1252")
        objects.extend([
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode("ascii"),
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content
            + b"endstream",
        ])

    objects[1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{page_id} 0 R' for page_id in page_ids)}] "
        f"/Count {len(page_ids)} >>"
    ).encode("ascii")
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_number, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{object_number} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    with open(path, "wb") as file:
        file.write(pdf)

def received_invoice(data):
    suppliers = [
        supplier
        for supplier in data.get("suppliers", [])
        if isinstance(supplier, dict) and str(supplier.get("name", "")).strip()
    ]
    if not suppliers:
        print("No suppliers are available. Add a supplier before booking in an invoice.")
        return

    print("Select a supplier:")
    for index, supplier in enumerate(suppliers, start=1):
        print(f"{index}. {supplier['name']}")

    try:
        selection = int(input("Enter supplier number: "))
    except ValueError:
        print("Supplier selection must be a number. Invoice not registered.")
        return
    if not 1 <= selection <= len(suppliers):
        print("Supplier selection is out of range. Invoice not registered.")
        return
    supplier = suppliers[selection - 1]

    description = input("Enter invoice item or service: ").strip()
    if not description:
        print("Description cannot be empty. Invoice not registered.")
        return
    try:
        gross_amount = float(input("Enter gross invoice amount (including VAT): "))
    except ValueError:
        print("Amount must be a valid number. Invoice not registered.")
        return
    if not math.isfinite(gross_amount) or gross_amount <= 0:
        print("Amount must be greater than zero. Invoice not registered.")
        return
    net_amount, vat_amount, gross_amount = calculate_vat(gross_amount)

    invoice_number = datetime.now().strftime("%Y%m%d%H%M%S%f")
    invoice_date = date.today().strftime("%Y-%m-%d")
    received_invoice = {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "supplier": supplier["name"],
        "supplier_contact": supplier.get("contact", ""),
        "description": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "gross_amount": gross_amount,
        "vat_rate": VAT_RATE,
    }

    data.setdefault("received_invoices", [])
    data["received_invoices"].append(received_invoice)
    data["expenses"].append({
        "title": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "category": "Supplier invoice",
        "date": date.today().strftime("%Y-%m"),
    })
    save_accounts(data)

    print(f"Invoice registered successfully: {invoice_number}")
    print(f"Amount due: {gross_amount:,.2f} (including VAT)")
    print(f"VAT ({VAT_RATE:g}%): {vat_amount:,.2f}")
    print(f"Net amount: {net_amount:,.2f} (excluding VAT)")

def received_receipts(data):
    suppliers = [supplier
        for supplier in data.get("suppliers", [])
        if isinstance(supplier, dict) and str(supplier.get("name", "")).strip()
    ]
    if not suppliers:
        print("No suppliers are available. Add a supplier before booking in a receips.")
        return

    print("Select a supplier:")
    for index, supplier in enumerate(suppliers, start=1):
        print(f"{index}. {supplier['name']}")

    try:
        selection = int(input("Enter supplier number: "))
    except ValueError:
        print("Supplier selection must be a number. Receipt not registered.")
        return
    if not 1 <= selection <= len(suppliers):
        print("Supplier selection is out of range. Receipt not registered.")
        return
    supplier = suppliers[selection - 1]

    description = input("Enter receipt item or service: ").strip()
    if not description:
        print("Description cannot be empty. Receipt not registered.")
        return
    try:
        gross_amount = float(input("Enter gross receipt amount (including VAT): "))
    except ValueError:
        print("Amount must be a valid number. Reciept not registered.")
        return
    if not math.isfinite(gross_amount) or gross_amount <= 0:
        print("Amount must be greater than zero. Reciept not registered.")
        return
    net_amount, vat_amount, gross_amount = calculate_vat(gross_amount)

    receipt_number = datetime.now().strftime("%Y%m%d%H%M%S%f")
    receipt_date = date.today().strftime("%Y-%m-%d")
    received_receipt = {
        "receipt_number": receipt_number,
        "receipt_date": receipt_date,
        "supplier": supplier["name"],
        "supplier_contact": supplier.get("contact", ""),
        "description": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "gross_amount": gross_amount,
        "vat_rate": VAT_RATE,
    }

    data.setdefault("received_receipts", [])
    data["received_receipts"].append(received_receipt)
    data["expenses"].append({
        "title": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "category": "Supplier receipt",
        "date": date.today().strftime("%Y-%m"),
    })
    save_accounts(data)
    print(f"Receipt registered successfully: {receipt_number}")
    print(f"Amount received: {gross_amount:,.2f} (including VAT)")
    print(f"VAT ({VAT_RATE:g}%): {vat_amount:,.2f}")
    print(f"Net amount: {net_amount:,.2f} (excluding VAT)")

def generated_receipts(data):
    customers = [customer
        for customer in data.get("customers", [])
        if isinstance(customer, dict) and str(customer.get("name", "")).strip()
    ]
    if not customers:
        print("No customers are available. Add a customer before booking in a receipt.")
        return
    print("Select a customer:")
    for index, customer in enumerate(customers, start=1):
        print(f"{index}. {customer['name']}")

    try:
        selection = int(input("Enter customer number: "))
    except ValueError:
        print("Customer selection must be a number. Receipt not registered.")
        return
    if not 1 <= selection <= len(customers):
        print("Customer selection is out of range. Receipt not registered.")
        return
    customer = customers[selection - 1]
    description = input("Enter receipt item or service: ").strip()
    if not description:
        print("Description cannot be empty. Receipt not registered.")
        return
    try:
        gross_amount = float(input("Enter gross receipt amount (including VAT): "))
    except ValueError:
        print("Amount must be a valid number. Receipt not registered.")
        return
    if not math.isfinite(gross_amount) or gross_amount <= 0:
        print("Amount must be greater than zero. Receipt not registered.")
        return
    net_amount, vat_amount, gross_amount = calculate_vat(gross_amount)

    receipt_number = datetime.now().strftime("%Y%m%d%H%M%S%f")
    receipt_date = date.today().strftime("%Y-%m-%d")
    lines = [
        "RECEIPT OF PAYMENT",
        f"Receipt number: {receipt_number}",
        f"Receipt date: {receipt_date}",
        "",
        "Received from:",
        f"Customer: {customer['name']}",
        f"Contact: {customer.get('contact', '')}",
        "",
        "Description",
        description,
        "",
        f"Amount received: {gross_amount:,.2f} (including VAT)",
        f"VAT ({VAT_RATE:g}%): {vat_amount:,.2f}",
        f"Net amount: {net_amount:,.2f} (excluding VAT)",
    ]
    wrapped_lines = [
        line
        for text in lines
        for line in (textwrap.wrap(str(text), width=78) or [""])
    ]
    output_path = f"receipt-{receipt_number}.pdf"
    try:
        _write_invoice_pdf(output_path, wrapped_lines)
    except OSError as error:
        print(f"Could not write receipt PDF: {error}")
        return

    generated_receipts = {
        "receipt_number": receipt_number,
        "receipt_date": receipt_date,
        "customer": customer["name"],
        "customer_contact": customer.get("contact", ""),
        "description": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "gross_amount": gross_amount,
        "vat_rate": VAT_RATE,
        "pdf_path": output_path,
    }
    data.setdefault("generated_receipts", [])
    data["generated_receipts"].append(generated_receipts)
    data["income"].append({
        "title": description,
        "amount": gross_amount,
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "category": "Customer receipt",
        "date": date.today().strftime("%Y-%m"),
    })
    save_accounts(data)
    print(f"Receipt generated: {output_path}")



def recieved_invoice(data):
    """Backward-compatible misspelled alias."""
    return received_invoice(data)




# - Profit and loss statements

def main():
    accounts = load_data()
    invoice_reminder_email(accounts)
    invoice_payment_check(accounts)
    menu = {
        "1": ("Add income", add_income),
        "2": ("Add expense", add_expense),
        "3": ("Add customer", add_customer),
        "4": ("View customers", view_customers),
        "5": ("Delete customer", delete_customer),
        "6": ("Add supplier", add_supplier),
        "7": ("View suppliers", view_suppliers),
        "8": ("Delete supplier", delete_supplier),
        "9": ("Generate invoice", generate_invoice),
        "10": ("Register received invoice", received_invoice),
        "11": ("Generate receipt", generated_receipts),
        "12": ("Register received receipt", received_receipts),
        "13": ("Calculate total received VAT", lambda data: print(f"Total received VAT: {total_received_vat(data):,.2f}")),
        "14": ("Calculate total paid VAT", lambda data: print(f"Total paid VAT: {total_paid_vat(data):,.2f}")),
        "15": ("Export data to CSV", lambda data: export_to_csv(data, "accounts.csv")),
    }

    while True:
        print("\nSmall Business Accounting System")
        for number, (description, _) in menu.items():
            print(f"{number}. {description}")
        print("0. Exit")

        try:
            choice = input("Enter your choice: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if choice == "0":
            print("Goodbye!")
            break
        if choice in menu:
            menu[choice][1](accounts)
        else:
            print("Invalid choice. Please enter a number from 0 to 15.")


if __name__ == "__main__":
    main()
