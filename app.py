import os
import sqlite3
import streamlit as str  # Usamos 'str' o 'st', usemos st por estándar
import streamlit as st

# Configuración de la página web (Modo Oscuro nativo de Streamlit)
st.set_page_config(page_title="Gestor Multimedia", layout="wide")

DATABASE = 'datos_proyecto.db'
UPLOAD_FOLDER = os.path.join('static', 'uploads')

# Crear carpetas si no existen
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Conexión a la base de datos local
def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

# Inicializar Base de Datos
conn = get_db_connection()
conn.execute('''
    CREATE TABLE IF NOT EXISTS registros_alumnos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_alumno TEXT NOT NULL,
        ruta_imagen TEXT NOT NULL,
        ruta_video TEXT NOT NULL,
        ruta_audio TEXT NOT NULL,
        ruta_pdf TEXT NOT NULL,
        fecha_subida TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')
conn.commit()
conn.close()

# --- INTERFAZ GRÁFICA (100% PYTHON) ---
st.title("🚀 Gestor Multimedia Local")
st.write("Sube y visualiza tus archivos")

# Creamos dos columnas en la pantalla (Izquierda: Formulario, Derecha: Tabla)
col1, col2 = st.columns([1, 2])

with col1:
    st.header("📝 Nuevo Registro")
    
    # Inputs de texto y archivos
    nombre = st.text_input("Nombre del Alumno", placeholder="Ej. Oscar MV")
    
    file_img = st.file_uploader("1. Selecciona una Imagen", type=['png', 'jpg', 'jpeg'])
    file_vid = st.file_uploader("2. Selecciona un Video", type=['mp4', 'avi', 'mov'])
    file_aud = st.file_uploader("3. Selecciona un Audio", type=['mp3', 'wav'])
    file_pdf = st.file_uploader("4. Selecciona un PDF", type=['pdf'])

    # Botón para guardar
    if st.button("Guardar en la Base de Datos", type="primary"):
        if nombre and file_img and file_vid and file_aud and file_pdf:
            try:
                # Definir rutas físicas
                prefix = nombre.replace(" ", "_") + "_"
                path_img = prefix + file_img.name
                path_vid = prefix + file_vid.name
                path_aud = prefix + file_aud.name
                path_pdf = prefix + file_pdf.name

                # Guardar los archivos físicamente en el disco
                with open(os.path.join(UPLOAD_FOLDER, path_img), "wb") as f:
                    f.write(file_img.getbuffer())
                with open(os.path.join(UPLOAD_FOLDER, path_vid), "wb") as f:
                    f.write(file_vid.getbuffer())
                with open(os.path.join(UPLOAD_FOLDER, path_aud), "wb") as f:
                    f.write(file_aud.getbuffer())
                with open(os.path.join(UPLOAD_FOLDER, path_pdf), "wb") as f:
                    f.write(file_pdf.getbuffer())

                # Guardar registros en SQLite
                conn = get_db_connection()
                conn.execute('''
                    INSERT INTO registros_alumnos (nombre_alumno, ruta_imagen, ruta_video, ruta_audio, ruta_pdf)
                    VALUES (?, ?, ?, ?, ?)
                ''', (nombre, path_img, path_vid, path_aud, path_pdf))
                conn.commit()
                conn.close()

                st.success("¡Todo guardado con éxito localmente!")
                st.rerun() # Recargar la página para mostrar los cambios
            except Exception as e:
                st.error(f"Error al guardar los archivos: {e}")
        else:
            st.warning("Por favor, llena el nombre y sube los 4 archivos obligatorios.")

with col2:
    st.header("🗄️ Registros Guardados")
    
    # Consultar datos para mostrarlos
    conn = get_db_connection()
    alumnos = conn.execute('SELECT * FROM registros_alumnos ORDER BY fecha_subida DESC').fetchall()
    conn.close()

    if alumnos:
        for alumno in alumnos:
            # Creamos una pequeña tarjeta visual por cada alumno en la lista
            with st.expander(f"👤 {alumno['nombre_alumno']}"):
                st.write(f"**Fecha de subida:** {alumno['fecha_subida']}")
                
                # Botones de descarga/visualización directa para cada archivo
                st.download_button("🖼️ Descargar Imagen", data=open(os.path.join(UPLOAD_FOLDER, alumno['ruta_imagen']), "rb"), file_name=alumno['ruta_imagen'])
                st.download_button("🎬 Descargar Video", data=open(os.path.join(UPLOAD_FOLDER, alumno['ruta_video']), "rb"), file_name=alumno['ruta_video'])
                st.download_button("🎵 Descargar Audio", data=open(os.path.join(UPLOAD_FOLDER, alumno['ruta_audio']), "rb"), file_name=alumno['ruta_audio'])
                st.download_button("📄 Descargar PDF", data=open(os.path.join(UPLOAD_FOLDER, alumno['ruta_pdf']), "rb"), file_name=alumno['ruta_pdf'])
    else:
        st.info("Aún no hay registros en el sistema.")