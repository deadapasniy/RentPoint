import os
import psycopg2
from datetime import datetime
from flask import Flask, jsonify, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.secret_key = 'secret_key_for_rp'

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

def get_db_connection():
    conn = psycopg2.connect(
        host="db", database="rentpoint_db", user="admin", password="root"
    )
    return conn

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

class User(UserMixin):
    def __init__(self, id, name, email, role):
        self.id = id
        self.name = name
        self.email = email
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT user_id, full_name, email, role FROM users WHERE user_id = %s", (user_id,))
    user_data = cur.fetchone()
    cur.close()
    conn.close()
    if user_data:
        return User(id=user_data[0], name=user_data[1], email=user_data[2], role=user_data[3])
    return None

@app.route('/')
def index():
    sort_by = request.args.get('sort', 'newest')
    search_query = request.args.get('search', '')

    conn = get_db_connection()
    cur = conn.cursor()

    sql = """
        SELECT a.title, l.city, a.price_per_night, a.description, a.apartment_id, a.image_url
        FROM apartments a
        JOIN locations l ON a.location_id = l.location_id
        WHERE 1=1
        """
    params = []

    if search_query:
        sql += " AND (a.title ILIKE %s OR a.description ILIKE %s OR l.city ILIKE %s)"
        search_pattern = f"%{search_query}%"
        params.extend([search_pattern, search_pattern, search_pattern])

    if sort_by == 'price_asc':
        sql += " ORDER BY a.price_per_night ASC"
    elif sort_by == 'price_desc':
        sql += " ORDER BY a.price_per_night DESC"
    elif sort_by == 'city':
        sql += " ORDER BY l.city ASC"
    else:
        sql += " ORDER BY a.apartment_id DESC"

    cur.execute(sql, tuple(params))
    apartments_data = cur.fetchall()
    cur.close()
    conn.close()

    return render_template('index.html', apartments=apartments_data, current_sort=sort_by)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['full_name']
        email = request.form['email']
        password = request.form['password']
        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'guest')",
                        (name, email, hashed_password))
            conn.commit()
            flash('Реєстрація успішна! Тепер увійдіть.', 'success')
            return redirect(url_for('login'))
        except psycopg2.IntegrityError:
            conn.rollback()
            flash('Такий email вже існує.', 'danger')
        finally:
            cur.close()
            conn.close()

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT user_id, full_name, email, role, password_hash FROM users WHERE email = %s", (email,))
        user_data = cur.fetchone()
        cur.close()
        conn.close()

        if user_data and check_password_hash(user_data[4], password):
            user_obj = User(id=user_data[0], name=user_data[1], email=user_data[2], role=user_data[3])
            login_user(user_obj)
            flash('Ви успішно увійшли!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Невірний email або пароль', 'danger')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Ви вийшли з системи.', 'info')
    return redirect(url_for('login'))

@app.route('/book/<int:apartment_id>', methods=('GET', 'POST'))
@login_required
def book_apartment(apartment_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT title, price_per_night FROM apartments WHERE apartment_id = %s", (apartment_id,))
    apt = cur.fetchone()

    if not apt: return "Квартиру не знайдено", 404

    if request.method == 'POST':
        check_in = request.form['check_in']
        check_out = request.form['check_out']
        guest_id = current_user.id

        cur.execute("SELECT check_availability(%s, %s, %s)", (apartment_id, check_in, check_out))
        if not cur.fetchone()[0]:
            flash('Дати зайняті.', 'danger')
        elif check_out <= check_in:
            flash('Дата помилкова.', 'warning')
        else:
            d1 = datetime.strptime(check_in, '%Y-%m-%d')
            d2 = datetime.strptime(check_out, '%Y-%m-%d')
            total = (d2 - d1).days * float(apt[1])

            cur.execute("""
                INSERT INTO bookings (apartment_id, guest_id, check_in_date, check_out_date, total_price, status)
                VALUES (%s, %s, %s, %s, %s, 'confirmed')
            """, (apartment_id, guest_id, check_in, check_out, total))
            conn.commit()
            flash(f'Успішно! Рахунок: {total} грн.', 'success')
            return redirect(url_for('index'))

    cur.close()
    conn.close()
    return render_template('booking.html', apartment_title=apt[0])

@app.route('/profile')
@login_required
def profile():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT b.booking_id, a.title, l.city, b.check_in_date, b.check_out_date, b.total_price, b.status
        FROM bookings b
        JOIN apartments a ON b.apartment_id = a.apartment_id
        JOIN locations l ON a.location_id = l.location_id
        WHERE b.guest_id = %s
        ORDER BY b.created_at DESC
    """, (current_user.id,))
    my_bookings = cur.fetchall()

    cur.execute("""
        SELECT apartment_id, title, price_per_night, image_url
        FROM apartments
        WHERE host_id = %s
        ORDER BY created_at DESC
    """, (current_user.id,))
    my_apartments = cur.fetchall()

    cur.close()
    conn.close()

    return render_template('profile.html', bookings=my_bookings, my_listings=my_apartments)

@app.route('/create', methods=('GET', 'POST'))
@login_required
def create_apartment():
    if request.method == 'POST':
        title = request.form['title']
        city = request.form['city']
        price = request.form['price']
        description = request.form['description']
        address = request.form['address']

        files = request.files.getlist('images')

        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("SELECT location_id FROM locations WHERE city = %s", (city,))
        loc = cur.fetchone()
        if not loc:
            cur.execute("INSERT INTO locations (city, country) VALUES (%s, 'Україна') RETURNING location_id", (city,))
            location_id = cur.fetchone()[0]
        else:
            location_id = loc[0]

        cover_image = 'default.jpg'
        saved_filenames = []

        import time
        from werkzeug.utils import secure_filename

        for file in files:
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                unique_name = f"{int(time.time())}_{len(saved_filenames)}_{filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_name))
                saved_filenames.append(unique_name)

        if saved_filenames:
            cover_image = saved_filenames[0]

        try:
            cur.execute("""
                INSERT INTO apartments (host_id, location_id, title, description, price_per_night, address, max_guests, image_url)
                VALUES (%s, %s, %s, %s, %s, %s, 2, %s) RETURNING apartment_id
            """, (current_user.id, location_id, title, description, price, address, cover_image))

            new_apartment_id = cur.fetchone()[0]

            for img_name in saved_filenames:
                cur.execute("INSERT INTO apartment_images (apartment_id, image_url) VALUES (%s, %s)", (new_apartment_id, img_name))

            conn.commit()
            flash('Оголошення успішно додано!', 'success')
            return redirect(url_for('index'))
        except Exception as e:
            conn.rollback()
            flash(f'Помилка: {e}', 'danger')
        finally:
            cur.close()
            conn.close()

    return render_template('create_apartment.html')

@app.route('/edit/<int:apartment_id>', methods=('GET', 'POST'))
@login_required
def edit_apartment(apartment_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM apartments WHERE apartment_id = %s", (apartment_id,))
    apt = cur.fetchone()

    if not apt:
        cur.close(); conn.close()
        return "Квартиру не знайдено", 404

    if apt[1] != current_user.id:
        cur.close(); conn.close()
        flash('Ви не маєте прав редагувати це оголошення!', 'danger')
        return redirect(url_for('index'))

    if request.method == 'POST':
        title = request.form['title']
        price = request.form['price']
        description = request.form['description']
        address = request.form['address']

        file = request.files['image']
        new_filename = None

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            import time
            new_filename = f"{int(time.time())}_{filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], new_filename))

            cur.execute("""
                UPDATE apartments
                SET title=%s, price_per_night=%s, description=%s, address=%s, image_url=%s
                WHERE apartment_id=%s
            """, (title, price, description, address, new_filename, apartment_id))

        else:
            cur.execute("""
                UPDATE apartments
                SET title=%s, price_per_night=%s, description=%s, address=%s
                WHERE apartment_id=%s
            """, (title, price, description, address, apartment_id))

        conn.commit()
        cur.close()
        conn.close()

        flash('Зміни збережено!', 'success')
        return redirect(url_for('apartment_detail', apartment_id=apartment_id))

    cur.execute("SELECT city FROM locations WHERE location_id = %s", (apt[2],))
    city_data = cur.fetchone()
    current_city = city_data[0] if city_data else ""

    cur.close()
    conn.close()

    return render_template('edit_apartment.html', apartment=apt, city=current_city)

@app.route('/delete_apartment/<int:apartment_id>', methods=['POST'])
@login_required
def delete_apartment(apartment_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT host_id, image_url FROM apartments WHERE apartment_id = %s", (apartment_id,))
    apt = cur.fetchone()

    if apt and apt[0] == current_user.id:
        cur.execute("DELETE FROM apartments WHERE apartment_id = %s", (apartment_id,))
        conn.commit()

        image_path = os.path.join(app.config['UPLOAD_FOLDER'], apt[1])
        if apt[1] != 'default.jpg' and os.path.exists(image_path):
            os.remove(image_path)

        flash('Оголошення видалено.', 'info')
    else:
        flash('Помилка доступу або квартиру не знайдено.', 'danger')

    cur.close()
    conn.close()
    return redirect(url_for('profile'))

@app.route('/apartment/<int:apartment_id>')
def apartment_detail(apartment_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT a.title, l.city, a.price_per_night, a.description, a.address, a.image_url, u.full_name, a.apartment_id, a.host_id
        FROM apartments a
        JOIN locations l ON a.location_id = l.location_id
        JOIN users u ON a.host_id = u.user_id
        WHERE a.apartment_id = %s
    """, (apartment_id,))
    apt = cur.fetchone()

    cur.execute("SELECT image_url FROM apartment_images WHERE apartment_id = %s", (apartment_id,))
    images_data = cur.fetchall()

    gallery = [img[0] for img in images_data]

    if not gallery and apt and apt[5]:
        gallery = [apt[5]]

    cur.close()
    conn.close()

    if not apt:
        return "Квартиру не знайдено", 404

    return render_template('detail.html', apartment=apt, gallery=gallery)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)