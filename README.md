# Small Business Copilot

A Streamlit + Python + MySQL capstone prototype for small shops and general stores. It follows the uploaded capstone workflow: bill capture → OCR/text extraction → human verification → MySQL records → analytics → reports and suggestions.

## Main features
- Owner registration and login (passwords are salted and hashed).
- Upload a handwritten/printed bill image.
- Optional OCR using Tesseract; OCR suggestions are editable and must be checked.
- Manual line-item entry when OCR cannot read a bill.
- Verified bill and product records stored in MySQL.
- Dashboard, sales analytics, product performance and CSV reports.
- Inventory records and low-stock warnings.
- Basic next-7-day demand estimates from recorded sales.
- Rule-based suggestions based on sales and stock.
- Admin overview of registered businesses (an admin account can be promoted in MySQL).

## Requirements
- Windows 10/11
- Python 3.10+
- MySQL Server (XAMPP MySQL is fine)
- Optional but recommended: Tesseract OCR engine for image text extraction

**SQLite is not used anywhere.** The app uses MySQL Connector/Python.

## Setup (XAMPP + MySQL)
1. Install/start XAMPP and click **Start** beside MySQL.
2. Open `http://localhost/phpmyadmin`.
3. Select the **SQL** tab and run the contents of `schema.sql`. This creates `small_business_copilot`.
4. Extract this ZIP to a normal folder, for example `D:\Small_Business_Copilot`.
5. Open Command Prompt/PowerShell in that folder.
6. Create and activate a virtual environment:

   ```powershell
   python -m venv venv
   .\venv\Scripts\activate
   ```
7. Install Python packages:

   ```powershell
   python -m pip install -r requirements.txt
   ```
8. If your XAMPP MySQL uses the default root account with no password, the defaults already work. Otherwise set environment variables before starting:

   ```powershell
   $env:DB_HOST="localhost"
   $env:DB_PORT="3306"
   $env:DB_USER="root"
   $env:DB_PASSWORD="your_mysql_password"
   $env:DB_NAME="small_business_copilot"
   ```
9. Start the application:

   ```powershell
   python -m streamlit run app.py
   ```
10. Streamlit will show a local URL, normally `http://localhost:8501`. Open it in your browser and register your shop.

You can also double-click `run_windows.bat` after setting up Python and MySQL.

## Optional OCR installation
The Python package `pytesseract` is only a connector. It also needs the Tesseract OCR program installed on Windows.
- Install the Tesseract OCR Windows application.
- If `tesseract.exe` is not automatically found, set `TESSERACT_CMD` to its full path, for example:

  ```powershell
  $env:TESSERACT_CMD="C:\Program Files\Tesseract-OCR\tesseract.exe"
  ```
- Restart Streamlit.

Handwriting recognition varies significantly with handwriting, image quality and language. This prototype does not promise perfect handwriting extraction. Always verify the extracted data. If OCR is unavailable or fails, manual entry still works.

## Create an admin account
1. Register a normal account through the app.
2. In phpMyAdmin, select `small_business_copilot` and run (replace the email):

   ```sql
   UPDATE users SET role='admin' WHERE email='admin@example.com';
   ```
3. Log out and log in again. The Admin overview will be available.

## Database tables
- `users`: owner/admin accounts and business identity
- `bills`: bill header, date, total, image path, verification state
- `bill_items`: product, quantity, unit, unit price and line total
- `inventory`: current stock and reorder threshold per business

## Important prototype notes
- Each owner sees only their own bills and inventory.
- A bill is saved as verified only after the owner clicks **Verify and save bill**.
- OCR confidence is a rough engine score, not a guarantee that a field is correct. Review every field and total.
- Demand estimates are simple averages, not a trained predictive model. They become more useful with sufficient clean historical data.
- Inventory quantities are manually maintained; bill uploads do not automatically deduct stock.
- Recommendations are basic, transparent rules rather than an AI chatbot.
- For production use, add HTTPS, stronger session controls, backups, audit logs, file-size limits, malware scanning and deployment secrets management.

## Troubleshooting
**Can't connect to MySQL:** Start MySQL in XAMPP. Check port 3306, username/password, and that `small_business_copilot` exists.

**`mysql.connector` not found:** Activate your venv and run `python -m pip install -r requirements.txt`.

**OCR returns no text:** Install Tesseract OCR separately and set `TESSERACT_CMD`. You can still use manual entry.

**Port 8501 is busy:** Run `python -m streamlit run app.py --server.port 8502`.
