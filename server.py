from flask import Flask, render_template, request, send_file, redirect, url_for, session
import os
import uuid
import json
from werkzeug.utils import secure_filename
from datetime import datetime
import tempfile
import logging

from processors import process_zoho, process_concur, allowed_file

app = Flask(__name__)
app.secret_key = 'your_super_secret_key'  # Change this in production!
app.config['UPLOAD_FOLDER'] = tempfile.gettempdir()
logging.basicConfig(level=logging.INFO)

# --- Path to external user list ---
USERS_FILE = os.path.join(os.path.dirname(__file__), 'users.json')

def load_users():
    """Load users from the JSON file."""
    try:
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"Failed to load users: {e}")
        return {}

# --- Login Page ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    users = load_users()

    if request.method == 'POST':
        username_input = request.form.get('username')
        password_input = request.form.get('password')
        
        if username_input in users and users[username_input] == password_input:
            session['logged_in'] = True
            session['username'] = username_input
            return redirect(url_for('index'))
        else:
            error = 'Invalid username or password'
            return render_template('login.html', error=error)

    return render_template('login.html')

# --- Logout ---
@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    session.pop('username', None)
    return redirect(url_for('login'))

# --- Main Upload Page ---
@app.route('/', methods=['GET', 'POST'])
def index():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        mode = request.form.get('mode')

        if 'report' not in request.files or 'master' not in request.files:
            error = "Please upload both files."
            return render_template('index.html', mode=mode, error=error, error_type="blue")

        report_file = request.files['report']
        master_file = request.files['master']

        if report_file.filename == '' or master_file.filename == '':
            error = "Files cannot be empty."
            return render_template('index.html', mode=mode, error=error, error_type="red")

        if not allowed_file(report_file.filename) or not allowed_file(master_file.filename):
            error = "Only .xlsx files are allowed."
            return render_template('index.html', mode=mode, error=error, error_type="red")

        unique_suffix = uuid.uuid4().hex
        report_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_filename(f"{unique_suffix}_report.xlsx"))
        master_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_filename(f"{unique_suffix}_master.xlsx"))

        report_file.save(report_path)
        master_file.save(master_path)

        try:
            if mode == 'zoho':
                df, header = process_zoho(report_path, master_path)
            elif mode == 'concur':
                df, header = process_concur(report_path, master_path)
            else:
                raise ValueError("Invalid mode selected.")

            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            output_filename = f"{mode.capitalize()}_{timestamp}.xlsx"
            output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)

            df.to_excel(output_path, index=False)

            response = send_file(output_path, as_attachment=True)

            @response.call_on_close
            def cleanup():
                for path in [report_path, master_path, output_path]:
                    try:
                        os.remove(path)
                    except Exception as e:
                        logging.warning(f"Cleanup failed for {path}: {e}")

            return response

        except Exception as e:
            logging.exception("Error while processing files.")
            error = "Processing failed. Please check the file format or content."
            return render_template('index.html', mode=mode, error=error, error_type="red")

    return render_template('index.html', username=session.get('username'))

# --- Start the app ---
if __name__ == '__main__':
    from waitress import serve
    print("Server running at http://127.0.0.1:5000")
    serve(app, host='127.0.0.1', port=5000)
