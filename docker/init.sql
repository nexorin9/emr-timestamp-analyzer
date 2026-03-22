-- EMR Timestamp Analyzer - Database Initialization Script
-- This script creates the necessary tables for storing EMR timestamp data
-- Compatible with MySQL 8.0+ and PostgreSQL 15+

-- ===========================================
-- Create Database (if not exists)
-- ===========================================
-- For MySQL: CREATE DATABASE IF NOT EXISTS emr_analyzer;
-- For PostgreSQL: Database is created via docker-compose

-- ===========================================
-- EMR Records Table
-- ===========================================
CREATE TABLE IF NOT EXISTS emr_records (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,  -- MySQL syntax
    -- For PostgreSQL, use: id BIGSERIAL PRIMARY KEY,
    record_id VARCHAR(100) NOT NULL,
    patient_id VARCHAR(100),
    record_type VARCHAR(50),
    department VARCHAR(100),
    operator VARCHAR(100),
    create_time DATETIME NOT NULL,
    char_count INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_record_id (record_id),
    INDEX idx_create_time (create_time),
    INDEX idx_department (department),
    INDEX idx_record_type (record_type)
);

-- ===========================================
-- Analysis Results Table
-- ===========================================
CREATE TABLE IF NOT EXISTS analysis_results (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,  -- MySQL syntax
    -- For PostgreSQL, use: id BIGSERIAL PRIMARY KEY,
    record_id VARCHAR(100) NOT NULL,
    overall_score DECIMAL(5, 4) NOT NULL,
    anomaly_level VARCHAR(20) NOT NULL,
    interval_score DECIMAL(5, 4),
    duration_score DECIMAL(5, 4),
    sequence_score DECIMAL(5, 4),
    distribution_score DECIMAL(5, 4),
    primary_factors JSON,  -- MySQL 5.7+ supports JSON
    details JSON,
    analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_record_id (record_id),
    INDEX idx_anomaly_level (anomaly_level),
    INDEX idx_overall_score (overall_score),
    INDEX idx_analyzed_at (analyzed_at)
);

-- ===========================================
-- Sample Data (for testing)
-- ===========================================
-- Uncomment to insert sample data:

-- INSERT INTO emr_records (record_id, patient_id, record_type, department, operator, create_time, char_count)
-- VALUES
--     ('N001', 'P001', '入院记录', '内科', 'Dr. Zhang', '2024-01-15 08:30:00', 1500),
--     ('N001', 'P001', '入院记录', '内科', 'Dr. Zhang', '2024-01-15 08:45:00', 1500),
--     ('N001', 'P001', '入院记录', '内科', 'Dr. Zhang', '2024-01-15 09:00:00', 1500),
--     ('A001', 'P002', '手术记录', '外科', 'Dr. Li', '2024-01-14 22:30:00', 2000),
--     ('A001', 'P002', '手术记录', '外科', 'Dr. Li', '2024-01-14 22:30:03', 2000),
--     ('A001', 'P002', '手术记录', '外科', 'Dr. Li', '2024-01-14 22:30:06', 2000),
--     ('A001', 'P002', '手术记录', '外科', 'Dr. Li', '2024-01-14 22:30:09', 2000),
--     ('A001', 'P002', '手术记录', '外科', 'Dr. Li', '2024-01-14 22:30:12', 2000);
