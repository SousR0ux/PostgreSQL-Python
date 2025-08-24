# clients_manager.py
# -*- coding: utf-8 -*-
"""
Программа управления клиентами (PostgreSQL + psycopg2)
Требования задания: хранить имя, фамилию, email, 0..N телефонов;
функции: create_db, add_client, add_phone, change_client, delete_phone, delete_client, find_client.
"""

import psycopg2
from psycopg2.extras import RealDictCursor


def create_db(conn):
    """Создаёт структуру БД (таблицы). Повторный запуск — безопасен."""
    with conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS public.clients (
                id          SERIAL PRIMARY KEY,
                first_name  VARCHAR(100) NOT NULL,
                last_name   VARCHAR(100) NOT NULL,
                email       VARCHAR(255) UNIQUE
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS public.phones (
                id          SERIAL PRIMARY KEY,
                client_id   INT NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
                phone       VARCHAR(50) NOT NULL,
                CONSTRAINT uq_client_phone UNIQUE (client_id, phone)
            );
        """)
    print("✅ Таблицы проверены/созданы.")


def add_client(conn, first_name, last_name, email=None, phones=None):
    """
    Добавляет клиента. Можно сразу передать список телефонов.
    Возвращает id клиента.
    """
    with conn, conn.cursor() as cur:
        cur.execute("""
            INSERT INTO public.clients (first_name, last_name, email)
            VALUES (%s, %s, %s)
            RETURNING id;
        """, (first_name, last_name, email))
        client_id = cur.fetchone()[0]

        if phones:
            for ph in phones:
                cur.execute("""
                    INSERT INTO public.phones (client_id, phone)
                    VALUES (%s, %s)
                    ON CONFLICT (client_id, phone) DO NOTHING;
                """, (client_id, ph))
    print(f"✅ Добавлен клиент id={client_id}")
    return client_id


def add_phone(conn, client_id, phone):
    """Добавляет телефон существующему клиенту."""
    with conn, conn.cursor() as cur:
        cur.execute("""
            INSERT INTO public.phones (client_id, phone)
            VALUES (%s, %s)
            ON CONFLICT (client_id, phone) DO NOTHING;
        """, (client_id, phone))
    print(f"✅ Телефон добавлен клиенту id={client_id}")


def change_client(conn, client_id, first_name=None, last_name=None, email=None, phones=None):
    """
    Изменяет данные клиента. Поля, где None — не трогаем.
    Параметр phones (список) — полная замена телефонов клиента (опционально).
    """
    with conn, conn.cursor() as cur:
        # динамически обновим только переданные поля
        fields, values = [], []
        if first_name is not None:
            fields.append("first_name=%s")
            values.append(first_name)
        if last_name is not None:
            fields.append("last_name=%s")
            values.append(last_name)
        if email is not None:
            fields.append("email=%s")
            values.append(email)

        if fields:
            values.append(client_id)
            cur.execute(f"UPDATE public.clients SET {', '.join(fields)} WHERE id=%s;", values)

        if phones is not None:
            # полная замена телефонов
            cur.execute("DELETE FROM public.phones WHERE client_id=%s;", (client_id,))
            for ph in phones:
                cur.execute("""
                    INSERT INTO public.phones (client_id, phone)
                    VALUES (%s, %s)
                    ON CONFLICT (client_id, phone) DO NOTHING;
                """, (client_id, ph))
    print(f"✅ Клиент id={client_id} обновлён.")


def delete_phone(conn, client_id, phone):
    """Удаляет конкретный телефон клиента."""
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM public.phones WHERE client_id=%s AND phone=%s;", (client_id, phone))
    print(f"🗑️ Удалён телефон {phone} у клиента id={client_id}.")


def delete_client(conn, client_id):
    """Удаляет клиента и все его телефоны (ON DELETE CASCADE)."""
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM public.clients WHERE id=%s;", (client_id,))
    print(f"🗑️ Клиент id={client_id} удалён.")


def find_client(conn, first_name=None, last_name=None, email=None, phone=None):
    """
    Ищет клиентов по любому сочетанию параметров.
    Возвращает список словарей: клиент + телефоны (массив).
    """
    where, params = [], []
    if first_name:
        where.append("c.first_name ILIKE %s")
        params.append(f"%{first_name}%")
    if last_name:
        where.append("c.last_name ILIKE %s")
        params.append(f"%{last_name}%")
    if email:
        where.append("c.email ILIKE %s")
        params.append(f"%{email}%")
    if phone:
        where.append("EXISTS (SELECT 1 FROM public.phones p WHERE p.client_id=c.id AND p.phone ILIKE %s)")
        params.append(f"%{phone}%")

    sql = f"""
        SELECT c.id, c.first_name, c.last_name, c.email,
               COALESCE(array_agg(p.phone ORDER BY p.id) FILTER (WHERE p.phone IS NOT NULL), '{{}}') AS phones
        FROM public.clients c
        LEFT JOIN public.phones p ON p.client_id = c.id
        {"WHERE " + " AND ".join(where) if where else ""}
        GROUP BY c.id, c.first_name, c.last_name, c.email
        ORDER BY c.id;
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def demo(conn):
    """Небольшая демонстрация всех функций."""
    print("\n=== DEMO START ===")
    create_db(conn)

    # 1) добавим пару клиентов
    ivan_id = add_client(conn, "Иван", "Петров", "ivan.petrov@example.com", phones=["+7-900-111-22-33"])
    anna_id = add_client(conn, "Анна", "Сидорова", "anna.sid@example.com")

    # 2) добавим Анне телефоны
    add_phone(conn, anna_id, "+7-921-555-66-77")
    add_phone(conn, anna_id, "+7-921-555-66-88")

    # 3) изменим данные Ивана (заменим телефоны полностью)
    change_client(conn, ivan_id, email="ivan.p@example.com", phones=["+7-900-000-00-00", "+7-900-123-45-67"])

    # 4) удалим один телефон у Анны
    delete_phone(conn, anna_id, "+7-921-555-66-88")

    # 5) поиск
    print("\n— Поиск по имени 'Иван':")
    for row in find_client(conn, first_name="Иван"):
        print(dict(row))

    print("\n— Поиск по телефону '900-123':")
    for row in find_client(conn, phone="900-123"):
        print(dict(row))

    # 6) удалим Анну
    delete_client(conn, anna_id)

    print("\n— Все клиенты после удаления Анны:")
    for row in find_client(conn):
        print(dict(row))

    print("=== DEMO END ===\n")


if __name__ == "__main__":
    # Подключение (поменяй параметры при необходимости)
    conn = psycopg2.connect(
        dbname="clients_db", user="postgres", password="", host="localhost", port=5432
    )
    try:
        demo(conn)
    finally:
        conn.close()
