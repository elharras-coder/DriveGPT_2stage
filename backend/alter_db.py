import sqlite3

def upgrade_db():
    conn = sqlite3.connect('/opt/drivegpt/data/drivegpt.db')
    cursor = conn.cursor()
    
    # 1. Add cost to requests
    try:
        cursor.execute("ALTER TABLE requests ADD COLUMN cost INTEGER DEFAULT 0")
        print("requests.cost added")
    except Exception as e:
        print("requests.cost error:", e)
        
    # 2. Add is_new_user to bot_users
    try:
        cursor.execute("ALTER TABLE bot_users ADD COLUMN is_new_user BOOLEAN DEFAULT 1")
        print("bot_users.is_new_user added")
    except Exception as e:
        print("bot_users.is_new_user error:", e)
        
    # 3. Add positive_balance to bot_users
    try:
        cursor.execute("ALTER TABLE bot_users ADD COLUMN positive_balance BOOLEAN DEFAULT 0")
        print("bot_users.positive_balance added")
    except Exception as e:
        print("bot_users.positive_balance error:", e)

    conn.commit()
    conn.close()

if __name__ == "__main__":
    upgrade_db()
