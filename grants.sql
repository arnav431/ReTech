-- Apply as schema owner after init-db, with a separately provisioned retech_app role.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO retech_app;
GRANT SELECT, INSERT ON account, firebase_identity, sale TO retech_app;
GRANT UPDATE (history, password_hash, username) ON account TO retech_app;
GRANT SELECT, INSERT, DELETE ON listing, saved_item, login_session TO retech_app;
-- PostgreSQL SELECT FOR UPDATE needs UPDATE permission on at least one column.
GRANT UPDATE (price, details) ON listing TO retech_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON request_window, authenticator, contact_details TO retech_app;
GRANT USAGE ON SEQUENCE account_id_seq TO retech_app;
GRANT SELECT, INSERT, UPDATE ON profile_photo TO retech_app;
GRANT SELECT, INSERT, DELETE ON listing_photo TO retech_app;
GRANT SELECT, INSERT, DELETE ON gallery_photo TO retech_app;
