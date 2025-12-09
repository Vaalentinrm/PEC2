from flask import Flask, request, jsonify
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error
import jwt
import datetime
from functools import wraps
import os 
import time 

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# Configuración de reintento de conexión
MAX_RETRIES = 5
RETRY_DELAY = 3 # Segundos

# ==============================================================
# LEER CONFIGURACIÓN DE VARIABLES DE ENTORNO
# ==============================================================
app.config['SECRET_KEY'] = os.environ.get('JWT_SECRET', 'clave_secreta_fallback')

DB_HOST = os.environ.get('DB_HOST', 'db')
DB_USER = os.environ.get('DB_USER', 'user')
DB_PASSWORD = os.environ.get('DB_PASSWORD', 'password')
DB_NAME = os.environ.get('DB_NAME', 'citas_db')


# ==============================
#  CONEXIÓN A LA BASE DE DATOS (CON REINTENTO)
# ==============================
def get_db_connection():
    for i in range(MAX_RETRIES):
        try:
            conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME
            )
            print("Conexión a la BD exitosa.")
            return conn
        except Error as e:
            print(f"Intento {i+1}/{MAX_RETRIES} de conexión a la BD fallido. Error: {e}")
            if i < MAX_RETRIES - 1:
                time.sleep(RETRY_DELAY)
            else:
                return None 


# ==============================
#  DECORADOR DE AUTENTICACIÓN
# ==============================
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        if 'Authorization' in request.headers:
            header = request.headers['Authorization']
            if header.startswith('Bearer '):
                token = header.split(' ')[1]

        if not token:
            return jsonify({'error': 'Token faltante'}), 401

        try:
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=["HS256"])
            usuario_actual = {'id': data['id'], 'email': data['email']}
        except Exception as e:
            print("Error decodificando token:", e)
            return jsonify({'error': 'Token inválido'}), 401

        return f(usuario_actual, *args, **kwargs)
    return decorated


# ==============================
#  REGISTRO DE USUARIO
# ==============================
@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    nombre = data.get('nombre')
    email = data.get('email')
    password = data.get('password')

    if not nombre or not email or not password:
        return jsonify({'error': 'Faltan campos'}), 400

    conn = get_db_connection()
    if not conn: 
        return jsonify({'error': 'Error interno de conexión a la BD. El servicio no está disponible.'}), 503 

    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM usuarios WHERE email=%s", (email,))
        if cursor.fetchone():
            return jsonify({'error': 'El usuario ya existe'}), 400

        cursor.execute(
            "INSERT INTO usuarios (nombre, email, password) VALUES (%s, %s, %s)",
            (nombre, email, password)
        )
        conn.commit()
        return jsonify({'message': 'Usuario registrado correctamente'}), 201
    except Error as e:
        print(f"Error de base de datos durante el registro: {e}")
        return jsonify({'error': 'Error interno al registrar usuario'}), 500
    finally:
        if cursor: cursor.close() 
        if conn and conn.is_connected(): conn.close()


# ==============================
#  LOGIN DE USUARIO
# ==============================
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({'error': 'Faltan campos'}), 400

    conn = get_db_connection()
    if not conn: return jsonify({'error': 'Error interno de conexión a la BD. El servicio no está disponible.'}), 503

    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM usuarios WHERE email=%s AND password=%s", (email, password))
        user = cursor.fetchone()

        if not user:
            return jsonify({'error': 'Credenciales incorrectas'}), 401

        token = jwt.encode({
            'id': user['id'],
            'email': user['email'],
            'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=2)
        }, app.config['SECRET_KEY'], algorithm="HS256")

        return jsonify({'token': token, 'nombre': user['nombre']}), 200
    except Error as e:
        print(f"Error de base de datos durante el login: {e}")
        return jsonify({'error': 'Error interno al iniciar sesión'}), 500
    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()


# ==============================
#  OBTENER CITAS
# ==============================
@app.route('/citas', methods=['GET'])
@token_required
def listar_citas(usuario_actual):
    conn = get_db_connection()
    if not conn: return jsonify({'error': 'Error interno de conexión a la BD. El servicio no está disponible.'}), 503
    
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, tipo_intervencion, fecha FROM citas WHERE usuario_id = %s",
            (usuario_actual['id'],)
        )
        citas = cursor.fetchall()
        return jsonify(citas), 200
    except Error as e:
        print(f"Error de base de datos al listar citas: {e}")
        return jsonify({'error': 'Error interno al listar citas'}), 500
    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()


# ==============================
#  CREAR CITA (CON VALIDACIÓN DE FECHA)
# ==============================
@app.route('/citas', methods=['POST'])
@token_required
def añadir_cita(usuario_actual):
    data = request.get_json()
    tipo_intervencion = data.get('tipo_intervencion')
    fecha = data.get('fecha')

    if not tipo_intervencion or not fecha:
        return jsonify({'error': 'Faltan campos'}), 400
    
    # --- VERIFICACIÓN Y CONVERSIÓN DE FECHA ---
    try:
        fecha_obj = datetime.date.fromisoformat(fecha)
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido. Utiliza YYYY-MM-DD.'}), 400
    # ----------------------------------------

    conn = get_db_connection()
    if not conn: return jsonify({'error': 'Error interno de conexión a la BD. El servicio no está disponible.'}), 503
    
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO citas (usuario_id, tipo_intervencion, fecha) VALUES (%s, %s, %s)",
            (usuario_actual['id'], tipo_intervencion, fecha_obj) 
        )
        conn.commit()
        return jsonify({'message': 'Cita creada correctamente'}), 201
    except Error as e:
        print(f"Error de base de datos al crear cita: {e}")
        return jsonify({'error': 'Error interno al crear cita'}), 500
    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()


# ==============================
#  EDITAR CITA (CON VALIDACIÓN DE FECHA)
# ==============================
@app.route('/citas/<int:id>', methods=['PUT'])
@token_required
def editar_cita(usuario_actual, id):
    data = request.get_json()
    tipo_intervencion = data.get('tipo_intervencion')
    fecha = data.get('fecha')

    if not tipo_intervencion or not fecha:
        return jsonify({'error': 'Faltan campos para la edición'}), 400

    # --- VERIFICACIÓN Y CONVERSIÓN DE FECHA ---
    try:
        fecha_obj = datetime.date.fromisoformat(fecha)
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido. Utiliza YYYY-MM-DD.'}), 400
    # ----------------------------------------

    conn = get_db_connection()
    if not conn: return jsonify({'error': 'Error interno de conexión a la BD. El servicio no está disponible.'}), 503
    
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE citas
            SET tipo_intervencion=%s, fecha=%s
            WHERE id=%s AND usuario_id=%s
        """, (tipo_intervencion, fecha_obj, id, usuario_actual['id']))
        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({'error': 'No autorizado o cita no encontrada'}), 403

        return jsonify({'message': 'Cita actualizada correctamente'}), 200
    except Error as e:
        print(f"Error de base de datos al editar cita: {e}")
        return jsonify({'error': 'Error interno al editar cita'}), 500
    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()


# ==============================
#  ELIMINAR CITA
# ==============================
@app.route('/citas/<int:id>', methods=['DELETE'])
@token_required
def eliminar_cita(usuario_actual, id):
    conn = get_db_connection()
    if not conn: return jsonify({'error': 'Error interno de conexión a la BD. El servicio no está disponible.'}), 503
    
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM citas
            WHERE id=%s AND usuario_id=%s
        """, (id, usuario_actual['id']))
        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({'error': 'No autorizado o cita no encontrada'}), 403

        return jsonify({'message': 'Cita eliminada correctamente'}), 200
    except Error as e:
        print(f"Error de base de datos al eliminar cita: {e}")
        return jsonify({'error': 'Error interno al eliminar cita'}), 500
    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()


# ==============================
#  MAIN
# ==============================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)