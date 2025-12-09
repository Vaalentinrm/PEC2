-- Detener la creación de la base de datos si ya existe (la gestiona el docker-entrypoint)
-- Opcional: Esto ayuda a asegurar la ejecución de comandos.
FLUSH PRIVILEGES;

-- Crear la base de datos si no existe
CREATE DATABASE IF NOT EXISTS citas_db;

-- Usar la base de datos
USE citas_db;

-- Tabla de usuarios
-- La contraseña será HASHED en un proyecto real, pero para este ejemplo VARCHAR(255) es más robusto
CREATE TABLE IF NOT EXISTS usuarios (
  id INT AUTO_INCREMENT PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE,
  password VARCHAR(255) NOT NULL -- Cambiado a 255 por si acaso
);

-- Tabla de citas, vinculada al usuario
CREATE TABLE IF NOT EXISTS citas (
  id INT AUTO_INCREMENT PRIMARY KEY,
  usuario_id INT NOT NULL,
  tipo_intervencion VARCHAR(255) NOT NULL,
  fecha DATE NOT NULL,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
);

-- Opcional pero robusto: Asegurar que el usuario 'user' tenga permisos en la DB
-- El usuario 'user'@'%' es creado por defecto por el entrypoint
GRANT ALL PRIVILEGES ON citas_db.* TO 'user'@'%';
FLUSH PRIVILEGES;