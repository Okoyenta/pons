-- MySQL dump 10.13  Distrib 8.4.13, for Linux (aarch64)
--
-- Host: 10.10.2.20    Database: lumen_prod
-- ------------------------------------------------------
-- Server version	9.5.0-cloud

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!50503 SET NAMES utf8mb4 */;

--
-- Table structure for table `items`
--

DROP TABLE IF EXISTS `items`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `items` (
  `id` int NOT NULL,
  `note` text,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

LOCK TABLES `items` WRITE;
/*!40000 ALTER TABLE `items` DISABLE KEYS */;
INSERT INTO `items` VALUES (1,'plain');
INSERT INTO `items` VALUES (2,'holds INSERT INTO `items` VALUES (9) inside');
INSERT INTO `items` VALUES (3,'line one\nINSERT INTO `items` VALUES (8)');
/*!40000 ALTER TABLE `items` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `empty`
--

DROP TABLE IF EXISTS `empty`;
CREATE TABLE `empty` (
  `id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

LOCK TABLES `empty` WRITE;
UNLOCK TABLES;

DROP TABLE IF EXISTS `odd``name`;
CREATE TABLE `odd``name` (
  `id` int NOT NULL
) ENGINE=InnoDB;
LOCK TABLES `odd``name` WRITE;
INSERT INTO `odd``name` VALUES (1);
UNLOCK TABLES;

--
-- Temporary view structure for view `item_view`
--

DROP TABLE IF EXISTS `item_view`;
/*!50001 DROP VIEW IF EXISTS `item_view`*/;
SET @saved_cs_client     = @@character_set_client;
/*!50503 SET character_set_client = utf8mb4 */;
/*!50001 CREATE VIEW `item_view` AS SELECT
 1 AS `id`*/;
SET character_set_client = @saved_cs_client;

--
-- Final view structure for view `item_view`
--

/*!50001 DROP VIEW IF EXISTS `item_view`*/;
/*!50001 CREATE ALGORITHM=UNDEFINED */
/*!50013 DEFINER=`lumen_prod`@`10.10.0.0/255.255.0.0` SQL SECURITY DEFINER */
/*!50001 VIEW `item_view` AS select `items`.`id` AS `id` from `items` */;

-- Dump completed on 2026-12-24  2:00:04
