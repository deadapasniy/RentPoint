import psycopg2
import random
from faker import Faker
from werkzeug.security import generate_password_hash

NUM_USERS = 20
NUM_APARTMENTS = 50
IMAGE_POOL = ['1.jpg', '2.jpg', '3.jpg', '4.jpg', '5.jpg']

fake = Faker('uk_UA')

def get_db_connection():
    return psycopg2.connect(
        host="db",
        database="rentpoint_db",
        user="admin",
        password="root"
    )

def seed():
    conn = get_db_connection()
    cur = conn.cursor()

    print("🌱 Починаємо наповнення бази даних...")

    cities = ['Київ', 'Львів', 'Одеса', 'Харків', 'Дніпро', 'Івано-Франківськ', 'Чернівці', 'Ужгород', 'Житомир']
    location_ids = []

    for city in cities:
        cur.execute("SELECT location_id FROM locations WHERE city = %s", (city,))
        res = cur.fetchone()
        if not res:
            cur.execute("INSERT INTO locations (city, country) VALUES (%s, 'Україна') RETURNING location_id", (city,))
            loc_id = cur.fetchone()[0]
        else:
            loc_id = res[0]
        location_ids.append(loc_id)

    print(f"✅ Локації готові: {cities}")

    user_ids = []
    common_password = generate_password_hash('1234')

    for _ in range(NUM_USERS):
        profile = fake.simple_profile()
        email = profile['mail']
        name = profile['name']

        try:
            cur.execute("""
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'host') RETURNING user_id
            """, (name, email, common_password))
            user_ids.append(cur.fetchone()[0])
        except:
            pass

    print(f"✅ Створено {len(user_ids)} користувачів.")

    apartment_ids = []
    titles_adjectives = ['Затишна', 'Сучасна', 'Простора', 'Світла', 'Елітна', 'Бюджетна', 'Лофт', 'Студія']

    for _ in range(NUM_APARTMENTS):
        host_id = random.choice(user_ids)
        location_id = random.choice(location_ids)

        city_name = cities[location_ids.index(location_id)]
        title = f"{random.choice(titles_adjectives)} квартира ({city_name})"

        price = random.randint(500, 5000)
        address = fake.street_address()
        description = fake.text(max_nb_chars=200)

        cover_img = random.choice(IMAGE_POOL)

        cur.execute("""
            INSERT INTO apartments (host_id, location_id, title, description, price_per_night, address, max_guests, image_url)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING apartment_id
        """, (host_id, location_id, title, description, price, address, random.randint(1, 6), cover_img))

        new_apt_id = cur.fetchone()[0]
        apartment_ids.append(new_apt_id)

        for _ in range(random.randint(1, 4)):
            gallery_img = random.choice(IMAGE_POOL)
            cur.execute("INSERT INTO apartment_images (apartment_id, image_url) VALUES (%s, %s)", (new_apt_id, gallery_img))

    print(f"✅ Створено {NUM_APARTMENTS} квартир з фотографіями.")

    conn.commit()
    cur.close()
    conn.close()
    print("🎉 База даних успішно наповнена!")

if __name__ == '__main__':
    seed()