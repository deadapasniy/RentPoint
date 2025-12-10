import os
import psycopg2
from flask import Flask, jsonify

app = Flask(__name__)

def get_db_connection():
    conn = psycopg2.connect(
        host="db",              # Це назва сервісу з docker-compose!
        database="rentpoint_db",
        user="admin",
        password="root"
    )
    return conn

@app.route('/')
def index():
    conn = get_db_connection()
    cur = conn.cursor()

    # Виконуємо наш SQL запит з JOIN, який ми тестували раніше
    cur.execute("""
        SELECT a.title, l.city, a.price_per_night, a.description
        FROM apartments a
        JOIN locations l ON a.location_id = l.location_id;
    """)
    apartments = cur.fetchall()

    cur.close()
    conn.close()

    html_response = "<h1>Список доступних квартир</h1><ul>"
    for apt in apartments:
        html_response += f"<li><b>{apt[0]}</b> ({apt[1]}) - {apt[2]} грн/ніч <br><i>{apt[3]}</i></li><br>"
    html_response += "</ul>"

    return html_response

@app.route('/api/apartments')
def api_apartments():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM apartments;")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)