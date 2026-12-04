-- FraudShield : schéma PostgreSQL (généré depuis les modèles SQLAlchemy ; la référence reste Alembic).
-- Pour appliquer : psql -U fraudshield -d fraudshield -f database/schema.sql

CREATE TABLE revoked_tokens (
	jti VARCHAR(64) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (jti)
);

CREATE TABLE roles (
	id SERIAL NOT NULL, 
	name VARCHAR(32) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE users (
	id SERIAL NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	username VARCHAR(64), 
	password_hash VARCHAR(255) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	language VARCHAR(5) NOT NULL, 
	failed_attempts INTEGER NOT NULL, 
	locked_until TIMESTAMP WITH TIME ZONE, 
	last_login_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	actor_id INTEGER, 
	actor_label VARCHAR(254) NOT NULL, 
	action VARCHAR(64) NOT NULL, 
	resource_type VARCHAR(32) NOT NULL, 
	resource_id VARCHAR(64) NOT NULL, 
	metadata_json JSON NOT NULL, 
	ip VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	prev_hash VARCHAR(64) NOT NULL, 
	entry_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_actor_id ON audit_logs (actor_id);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE imports (
	id SERIAL NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	file_sha256 VARCHAR(64) NOT NULL, 
	imported_by INTEGER, 
	status VARCHAR(32) NOT NULL, 
	total_rows INTEGER NOT NULL, 
	accepted_rows INTEGER NOT NULL, 
	rejected_rows INTEGER NOT NULL, 
	scored_rows INTEGER NOT NULL, 
	alerts_created INTEGER NOT NULL, 
	errors_json JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(imported_by) REFERENCES users (id)
);

CREATE TABLE model_versions (
	id SERIAL NOT NULL, 
	version VARCHAR(64) NOT NULL, 
	artifact_uri VARCHAR(500) NOT NULL, 
	metrics_json JSON NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	created_by INTEGER, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITH TIME ZONE, 
	activated_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (version), 
	FOREIGN KEY(created_by) REFERENCES users (id), 
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE TABLE rules (
	id SERIAL NOT NULL, 
	code VARCHAR(32) NOT NULL, 
	name_i18n JSON NOT NULL, 
	description_i18n JSON NOT NULL, 
	justification TEXT NOT NULL, 
	rule_type VARCHAR(48) NOT NULL, 
	condition_config JSON NOT NULL, 
	weight INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	version INTEGER NOT NULL, 
	activated_at TIMESTAMP WITH TIME ZONE, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (code), 
	FOREIGN KEY(updated_by) REFERENCES users (id)
);

CREATE TABLE settings (
	key VARCHAR(64) NOT NULL, 
	value JSON, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_by INTEGER, 
	PRIMARY KEY (key), 
	FOREIGN KEY(updated_by) REFERENCES users (id)
);

CREATE TABLE user_roles (
	user_id INTEGER NOT NULL, 
	role_id INTEGER NOT NULL, 
	PRIMARY KEY (user_id, role_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE CASCADE
);

CREATE TABLE transactions (
	id SERIAL NOT NULL, 
	external_id VARCHAR(64) NOT NULL, 
	account_ref VARCHAR(64), 
	occurred_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	amount NUMERIC(18, 2) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	channel VARCHAR(32) NOT NULL, 
	merchant_category VARCHAR(64), 
	country_code VARCHAR(2), 
	device_ref VARCHAR(64), 
	label_fraud BOOLEAN, 
	import_id INTEGER, 
	data_json JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(import_id) REFERENCES imports (id)
);
CREATE INDEX ix_transactions_account_ref ON transactions (account_ref);
CREATE INDEX ix_transactions_channel ON transactions (channel);
CREATE UNIQUE INDEX ix_transactions_external_id ON transactions (external_id);
CREATE INDEX ix_transactions_import_id ON transactions (import_id);
CREATE INDEX ix_transactions_occurred_at ON transactions (occurred_at);
CREATE INDEX ix_tx_account_time ON transactions (account_ref, occurred_at);

CREATE TABLE risk_scores (
	id SERIAL NOT NULL, 
	transaction_id INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	rules_score FLOAT NOT NULL, 
	ml_score FLOAT, 
	risk_level VARCHAR(16) NOT NULL, 
	model_version VARCHAR(64), 
	rules_version VARCHAR(32) NOT NULL, 
	explanation_json JSON NOT NULL, 
	features_json JSON NOT NULL, 
	is_current BOOLEAN NOT NULL, 
	scored_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE CASCADE
);
CREATE INDEX ix_risk_scores_is_current ON risk_scores (is_current);
CREATE INDEX ix_risk_scores_risk_level ON risk_scores (risk_level);
CREATE INDEX ix_risk_scores_transaction_id ON risk_scores (transaction_id);

CREATE TABLE alerts (
	id SERIAL NOT NULL, 
	transaction_id INTEGER NOT NULL, 
	score_id INTEGER NOT NULL, 
	priority VARCHAR(16) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	assigned_to INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	due_at TIMESTAMP WITH TIME ZONE, 
	escalated_at TIMESTAMP WITH TIME ZONE, 
	first_action_at TIMESTAMP WITH TIME ZONE, 
	closed_at TIMESTAMP WITH TIME ZONE, 
	conclusion VARCHAR(24), 
	closure_reason TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (transaction_id), 
	FOREIGN KEY(transaction_id) REFERENCES transactions (id), 
	FOREIGN KEY(score_id) REFERENCES risk_scores (id), 
	FOREIGN KEY(assigned_to) REFERENCES users (id)
);
CREATE INDEX ix_alerts_assigned_to ON alerts (assigned_to);
CREATE INDEX ix_alerts_created_at ON alerts (created_at);
CREATE INDEX ix_alerts_priority ON alerts (priority);
CREATE INDEX ix_alerts_status ON alerts (status);

CREATE TABLE alert_events (
	id SERIAL NOT NULL, 
	alert_id INTEGER NOT NULL, 
	actor_id INTEGER, 
	event_type VARCHAR(32) NOT NULL, 
	old_value VARCHAR(255), 
	new_value VARCHAR(255), 
	data_json JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(alert_id) REFERENCES alerts (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);
CREATE INDEX ix_alert_events_alert_id ON alert_events (alert_id);

CREATE TABLE comments (
	id SERIAL NOT NULL, 
	alert_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	content TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(alert_id) REFERENCES alerts (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_comments_alert_id ON comments (alert_id);

CREATE TABLE investigations (
	id SERIAL NOT NULL, 
	alert_id INTEGER NOT NULL, 
	conclusion VARCHAR(24) NOT NULL, 
	closure_reason TEXT NOT NULL, 
	notes TEXT, 
	created_by INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	validated_by INTEGER, 
	validated_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(alert_id) REFERENCES alerts (id), 
	FOREIGN KEY(created_by) REFERENCES users (id), 
	FOREIGN KEY(validated_by) REFERENCES users (id)
);
CREATE INDEX ix_investigations_alert_id ON investigations (alert_id);
