-- 数据要素流通平台（decp）数据库初始化
-- 依据：MD01 物理模型总册、TA02 技术选型
-- 说明：单库 decp，23 张业务表；账号按域最小权限（MD01 §四）。

-- 客户端默认连接字符集为 latin1，需显式声明 utf8mb4，否则中文字面量会被二次编码
SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS decp
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE decp;

-- 运行账号：业务表 SELECT/INSERT/UPDATE；审计在线表仅 SELECT/INSERT；
-- 归档表仅 SELECT；幂等表额外允许 DELETE（TTL 清理）。
DROP USER IF EXISTS 'decp_app'@'%';
CREATE USER 'decp_app'@'%' IDENTIFIED BY 'decp_app_pwd';

GRANT SELECT, INSERT, UPDATE, DELETE ON decp.* TO 'decp_app'@'%';
-- 审计表的表级最小权限在 02_trade_finance.sql 建表后收紧

-- 报表与对账只读账号
DROP USER IF EXISTS 'decp_rpt'@'%';
CREATE USER 'decp_rpt'@'%' IDENTIFIED BY 'decp_rpt_pwd';
GRANT SELECT ON decp.* TO 'decp_rpt'@'%';

-- 归档任务账号（表级权限建表后授予）
DROP USER IF EXISTS 'decp_arch'@'%';
CREATE USER 'decp_arch'@'%' IDENTIFIED BY 'decp_arch_pwd';

-- DDL 账号仅部署流水线使用
DROP USER IF EXISTS 'decp_ddl'@'%';
CREATE USER 'decp_ddl'@'%' IDENTIFIED BY 'decp_ddl_pwd';
GRANT ALL PRIVILEGES ON decp.* TO 'decp_ddl'@'%';

FLUSH PRIVILEGES;
