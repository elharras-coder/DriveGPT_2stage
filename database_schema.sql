CREATE TABLE projects (
	id INTEGER NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	telegram_token VARCHAR(255), 
	bot_username VARCHAR(255), 
	bot_name VARCHAR(255), 
	status VARCHAR(50), 
	webhook_url VARCHAR(500), 
	messenger_type VARCHAR(50), 
	error_message TEXT, 
	created_at DATETIME, 
	updated_at DATETIME, phone TEXT, email TEXT, website TEXT, social_network TEXT, contact_person TEXT, description TEXT, logo TEXT, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_projects_id ON projects (id);
CREATE TABLE bot_users (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	telegram_id VARCHAR(50), 
	username VARCHAR(255), 
	first_name VARCHAR(255), 
	last_name VARCHAR(255), 
	email VARCHAR(255), 
	phone VARCHAR(50), 
	generations_count INTEGER, 
	generations_balance FLOAT, 
	first_purchase BOOLEAN, 
	messenger_type VARCHAR(50), 
	created_at DATETIME, 
	updated_at DATETIME, last_message TEXT, last_message_at DATETIME, is_new_user BOOLEAN DEFAULT 1, positive_balance BOOLEAN DEFAULT 0, is_store BOOLEAN DEFAULT 0, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);
CREATE INDEX ix_bot_users_id ON bot_users (id);
CREATE TABLE uploaded_files (
	id INTEGER NOT NULL, 
	project_id INTEGER, 
	original_name VARCHAR(255), 
	file_path VARCHAR(500) NOT NULL, 
	file_type VARCHAR(50), 
	file_size INTEGER, 
	expires_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);
CREATE INDEX ix_uploaded_files_id ON uploaded_files (id);
CREATE TABLE messages (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	bot_user_id INTEGER NOT NULL, 
	direction VARCHAR(10) NOT NULL, 
	text TEXT, 
	media_url VARCHAR(500), 
	media_type VARCHAR(50), 
	sent_by VARCHAR(20), 
	telegram_message_id VARCHAR(50), 
	created_at DATETIME, is_read BOOLEAN DEFAULT 1, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(bot_user_id) REFERENCES bot_users (id)
);
CREATE INDEX ix_messages_id ON messages (id);
CREATE TABLE requests (
	id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	bot_user_id INTEGER NOT NULL, 
	car_photo_url VARCHAR(500), 
	wheel_photo_url VARCHAR(500), 
	status VARCHAR(50), 
	result_url VARCHAR(500), 
	created_at DATETIME, cost INTEGER DEFAULT 0, service_name VARCHAR(255), 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(bot_user_id) REFERENCES bot_users (id)
);
CREATE INDEX ix_requests_id ON requests (id);
CREATE TABLE tariffs (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price REAL, generations REAL, project_id INTEGER, is_active BOOLEAN DEFAULT 1);
CREATE TABLE sqlite_sequence(name,seq);
CREATE TABLE payments (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, bot_user_id INTEGER, amount REAL, currency TEXT DEFAULT 'RUB', status TEXT DEFAULT 'pending', provider_payment_id TEXT, tariff_name TEXT, created_at DATETIME);
