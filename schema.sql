CREATE DATABASE ops;
USE ops;
CREATE TABLE site (id INT PRIMARY KEY,city VARCHAR(60) NOT NULL UNIQUE) ENGINE=InnoDB;
CREATE TABLE customer (id INT PRIMARY KEY, name VARCHAR(60) NOT NULL) ENGINE=InnoDB;
CREATE TABLE usage_record (
 id INT PRIMARY KEY, site_id INT NOT NULL, customer_id INT NOT NULL,
 billed_on DATE NOT NULL, hours_used INT NOT NULL CHECK(hours_used BETWEEN 1 AND 24),
 rate_usd DECIMAL(8,2) NOT NULL CHECK(rate_usd>0),
 FOREIGN KEY(site_id) REFERENCES site(id), FOREIGN KEY(customer_id) REFERENCES customer(id)
) ENGINE=InnoDB;
INSERT INTO site VALUES (1,'Los Angeles'),(2,'Tokyo'),(3,'Buenos Aires');
INSERT INTO customer SELECT seq,CONCAT('Customer ',seq) FROM seq_1_to_1000;
CREATE TABLE probe (id INT PRIMARY KEY, note VARCHAR(64) NOT NULL) ENGINE=InnoDB;
DELIMITER //
CREATE PROCEDURE invoice(IN who INT, IN start_day DATE, IN end_day DATE)
BEGIN
 IF start_day >= end_day THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Invalid invoice period'; END IF;
 SELECT c.name,s.city,SUM(u.hours_used*u.rate_usd) AS total_usd
 FROM usage_record u JOIN customer c ON c.id=u.customer_id JOIN site s ON s.id=u.site_id
 WHERE c.id=who AND u.billed_on>=start_day AND u.billed_on<end_day GROUP BY c.name,s.city;
END//
DELIMITER ;
