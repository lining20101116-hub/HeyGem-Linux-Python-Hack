#!/usr/bin/env python3
"""
Database initialization script for HeyGem.
Creates the database, initializes tables, and ensures default accounts exist.
"""

import configparser
import sys

import pymysql

from database import SessionLocal, create_user, get_user_by_username, init_database

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


EXPECTED_TEST_USERNAME = "testuser"
EXPECTED_TEST_PASSWORD = "test123"
EXPECTED_TEST_NICKNAME = "测试用户"
LEGACY_TEST_USERNAME = "test"


def create_database_if_not_exists():
    """Create the configured MySQL database if it does not already exist."""
    try:
        config = configparser.ConfigParser()
        config.read("config/config.ini")

        host = config.get("DATABASE", "host")
        port = config.getint("DATABASE", "port")
        user = config.get("DATABASE", "user")
        password = config.get("DATABASE", "password")
        database = config.get("DATABASE", "name")

        connection = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            charset="utf8mb4",
        )

        try:
            with connection.cursor() as cursor:
                cursor.execute(f"SHOW DATABASES LIKE '{database}'")
                result = cursor.fetchone()

                if not result:
                    cursor.execute(
                        f"CREATE DATABASE {database} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                    )
                    logger.info("Database '%s' created successfully", database)
                    print(f"Created database: {database}")
                else:
                    logger.info("Database '%s' already exists", database)
                    print(f"Database already exists: {database}")

            connection.commit()
            return True
        finally:
            connection.close()

    except Exception as e:
        logger.error("Error creating database: %s", str(e))
        print(f"Failed to create database: {e}")
        return False


def init_tables():
    """Initialize database tables."""
    try:
        print("Initializing database tables...")
        init_database()
        print("Database tables initialized.")
        return True
    except Exception as e:
        logger.error("Error initializing tables: %s", str(e))
        print(f"Failed to initialize tables: {e}")
        return False


def create_sample_users():
    """Ensure the default sample user is present and corrected."""
    try:
        print("Ensuring sample users...")

        db = SessionLocal()
        try:
            existing_user = get_user_by_username(db, EXPECTED_TEST_USERNAME)
            legacy_user = get_user_by_username(db, LEGACY_TEST_USERNAME)

            if existing_user:
                existing_user.set_password(EXPECTED_TEST_PASSWORD)
                if existing_user.nickname != EXPECTED_TEST_NICKNAME:
                    existing_user.nickname = EXPECTED_TEST_NICKNAME
                db.commit()
                print(
                    f"Sample user verified: {existing_user.username} / {EXPECTED_TEST_PASSWORD}"
                )
            elif legacy_user:
                legacy_user.username = EXPECTED_TEST_USERNAME
                legacy_user.nickname = EXPECTED_TEST_NICKNAME
                legacy_user.set_password(EXPECTED_TEST_PASSWORD)
                db.commit()
                print(
                    f"Renamed legacy sample user to: {legacy_user.username} / {EXPECTED_TEST_PASSWORD}"
                )
            else:
                test_user = create_user(
                    db=db,
                    username=EXPECTED_TEST_USERNAME,
                    nickname=EXPECTED_TEST_NICKNAME,
                    password=EXPECTED_TEST_PASSWORD,
                    user_type="user",
                    expire_days=30,
                )
                print(f"Created sample user: {test_user.username} / {EXPECTED_TEST_PASSWORD}")

            admin_user = get_user_by_username(db, "admin")
            if admin_user:
                print(f"Admin user exists: {admin_user.username}")
            else:
                print("Admin user is missing; please check database initialization.")

            return True
        finally:
            db.close()

    except Exception as e:
        logger.error("Error creating sample users: %s", str(e))
        print(f"Failed to ensure sample users: {e}")
        return False


def test_database_connection():
    """Verify the SQLAlchemy connection and basic query path."""
    try:
        print("Testing database connection...")

        db = SessionLocal()
        try:
            from database import User

            user_count = db.query(User).count()
            print(f"Database connection OK. Current users: {user_count}")
            return True
        finally:
            db.close()

    except Exception as e:
        logger.error("Database connection test failed: %s", str(e))
        print(f"Database connection test failed: {e}")
        return False


def show_database_info():
    """Print configured database connection info and simple table counts."""
    try:
        config = configparser.ConfigParser()
        config.read("config/config.ini")

        print("\nDatabase configuration:")
        print(f"  Host: {config.get('DATABASE', 'host')}")
        print(f"  Port: {config.get('DATABASE', 'port')}")
        print(f"  User: {config.get('DATABASE', 'user')}")
        print(f"  Name: {config.get('DATABASE', 'name')}")

        db = SessionLocal()
        try:
            from database import Model, Task, User

            user_count = db.query(User).count()
            model_count = db.query(Model).count()
            task_count = db.query(Task).count()

            print("\nDatabase counts:")
            print(f"  Users: {user_count}")
            print(f"  Models: {model_count}")
            print(f"  Tasks: {task_count}")
        finally:
            db.close()

    except Exception as e:
        print(f"Could not read database info: {e}")


def main():
    """Run the full initialization flow."""
    print("HeyGem database initialization")
    print("=" * 50)

    steps = [
        ("Create database", create_database_if_not_exists),
        ("Initialize tables", init_tables),
        ("Ensure sample users", create_sample_users),
        ("Test database connection", test_database_connection),
    ]

    success_count = 0
    total_steps = len(steps)

    for step_name, step_func in steps:
        print(f"\nStep: {step_name}")
        print("-" * 30)

        if step_func():
            success_count += 1
        else:
            print(f"Step failed: {step_name}")
            break

    print("\n" + "=" * 50)
    print(f"Completed: {success_count}/{total_steps} steps")

    if success_count == total_steps:
        print("Database initialization completed.")
        show_database_info()

        print("\nDefault accounts:")
        print("  Admin: admin / admin123")
        print(f"  Test : {EXPECTED_TEST_USERNAME} / {EXPECTED_TEST_PASSWORD}")

        print("\nStart command:")
        print("  python run_management.py")
        return True

    print("Database initialization failed. Check the logs above.")
    return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
