GRANT SELECT (role)
ON stockwise_db.users
TO 'stockwise_app'@'localhost';

SHOW GRANTS FOR 'stockwise_app'@'localhost';

SELECT user_id, role, is_active
FROM stockwise_db.users
WHERE user_id = 3;

