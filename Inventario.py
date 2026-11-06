import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import csv
import json
import os
import shutil
import hashlib
import hmac
import secrets
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
LIMITE_BAJO_STOCK = 10
MIN_PASSWORD = 8
CLAVE_POR_DEFECTO = "admin123"
ROL_ADMIN = "administrador"
ROL_USUARIO = "usuario"
PBKDF2_ITERACIONES = 200_000
PREFIJO_HASH = "pbkdf2_sha256$"
MAX_CENTAVOS = 10 ** 12      # 10 mil millones en moneda
MAX_CANTIDAD = 10 ** 9


# ---------------------------------------------------------------------------
# Utilidades de validación y formato
# ---------------------------------------------------------------------------
def a_centavos(valor):
    """Convierte un precio (texto o número) a centavos enteros. Lanza ValueError si es inválido."""
    texto = str(valor).strip().replace("$", "").replace(" ", "")
    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")      # "12,50" -> "12.50"
    else:
        texto = texto.replace(",", "")       # "1,234.50" -> "1234.50"
    try:
        d = Decimal(texto)
    except InvalidOperation:
        raise ValueError(f"precio inválido: '{valor}'")
    if not d.is_finite() or d < 0:
        raise ValueError(f"precio inválido: '{valor}' (debe ser un número positivo)")
    centavos = int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if centavos > MAX_CENTAVOS:
        raise ValueError("precio demasiado grande")
    return centavos


def validar_cantidad(valor):
    """Convierte a entero >= 0. Lanza ValueError si es inválida."""
    try:
        n = int(str(valor).strip())
    except ValueError:
        raise ValueError(f"cantidad inválida: '{valor}' (debe ser un número entero)")
    if n < 0 or n > MAX_CANTIDAD:
        raise ValueError("la cantidad debe ser un entero entre 0 y 1.000.000.000")
    return n


def formatear_precio(centavos, miles=False):
    d = Decimal(int(centavos)) / 100
    return f"{d:,.2f}" if miles else f"{d:.2f}"


# ---------------------------------------------------------------------------
# Contraseñas (PBKDF2 con sal; se acepta SHA-256 antiguo y se actualiza al iniciar sesión)
# ---------------------------------------------------------------------------
def hashear_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERACIONES)
    return f"{PREFIJO_HASH}{PBKDF2_ITERACIONES}${salt.hex()}${dk.hex()}"


def es_hash_antiguo(almacenado):
    return not almacenado.startswith(PREFIJO_HASH)


def verificar_password(password, almacenado):
    if es_hash_antiguo(almacenado):
        antiguo = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(antiguo, almacenado)
    try:
        _, iteraciones, salt_hex, hash_hex = almacenado.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iteraciones))
    except ValueError:
        return False
    return hmac.compare_digest(dk.hex(), hash_hex)


def validar_password_nueva(password):
    """Devuelve un mensaje de error, o None si la contraseña es aceptable."""
    if len(password) < MIN_PASSWORD:
        return f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres"
    if password == CLAVE_POR_DEFECTO:
        return "No puede usar la contraseña por defecto"
    return None


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------
class Producto:
    def __init__(self, nombre, cantidad, precio):
        nombre = str(nombre).strip()
        if not nombre:
            raise ValueError("el nombre del producto es obligatorio")
        self.nombre = nombre
        self.cantidad = validar_cantidad(cantidad)
        self.precio_centavos = a_centavos(precio)


class Usuario:
    def __init__(self, username, password, rol=ROL_USUARIO):
        self.username = username
        self.password = hashear_password(password)
        self.rol = rol


class SistemaUsuarios:
    def __init__(self, db_name="usuarios.db"):
        self.conn = sqlite3.connect(db_name)
        self.conn.row_factory = sqlite3.Row
        self.crear_tabla()
        self.crear_usuario_admin()

    def crear_tabla(self):
        with self.conn:
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    rol TEXT NOT NULL
                )
            ''')

    def crear_usuario_admin(self):
        fila = self.conn.execute("SELECT 1 FROM usuarios WHERE username = 'admin'").fetchone()
        if not fila:
            admin = Usuario("admin", CLAVE_POR_DEFECTO, ROL_ADMIN)
            with self.conn:
                self.conn.execute(
                    "INSERT INTO usuarios (username, password, rol) VALUES (?, ?, ?)",
                    (admin.username, admin.password, admin.rol))

    def admin_usa_clave_por_defecto(self):
        fila = self.conn.execute("SELECT password FROM usuarios WHERE username = 'admin'").fetchone()
        return bool(fila) and verificar_password(CLAVE_POR_DEFECTO, fila["password"])

    def verificar_usuario(self, username, password):
        fila = self.conn.execute("SELECT * FROM usuarios WHERE username = ?", (username,)).fetchone()
        if fila is None or not verificar_password(password, fila["password"]):
            return None
        if es_hash_antiguo(fila["password"]):      # migración transparente al hash nuevo
            with self.conn:
                self.conn.execute("UPDATE usuarios SET password = ? WHERE id = ?",
                                  (hashear_password(password), fila["id"]))
        return fila

    def agregar_usuario(self, username, password, rol=ROL_USUARIO):
        username = username.strip()
        if not username or rol not in (ROL_USUARIO, ROL_ADMIN):
            return False
        try:
            usuario = Usuario(username, password, rol)
            with self.conn:
                self.conn.execute(
                    "INSERT INTO usuarios (username, password, rol) VALUES (?, ?, ?)",
                    (usuario.username, usuario.password, usuario.rol))
            return True
        except sqlite3.IntegrityError:
            return False

    def cambiar_password(self, username, nueva_password):
        with self.conn:
            self.conn.execute("UPDATE usuarios SET password = ? WHERE username = ?",
                              (hashear_password(nueva_password), username))

    def obtener_usuarios(self):
        filas = self.conn.execute("SELECT username, rol FROM usuarios ORDER BY username").fetchall()
        return [(f["username"], f["rol"]) for f in filas]

    def eliminar_usuario(self, username, usuario_actual=None):
        if username == "admin" or username == usuario_actual:
            return False
        with self.conn:
            self.conn.execute("DELETE FROM usuarios WHERE username = ?", (username,))
        return True

    def cerrar_conexion(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass


# ---------------------------------------------------------------------------
# Inventario (acceso a datos)
# ---------------------------------------------------------------------------
class Inventario:
    def __init__(self, db_name="inventario.db", usuario="sistema", rol=ROL_USUARIO):
        self.db_name = db_name
        self.usuario = usuario
        self.rol = rol
        self.conn = sqlite3.connect(db_name)
        self.conn.row_factory = sqlite3.Row
        self.migrar_precios_a_centavos()
        self.crear_tabla()
        self.crear_tabla_historial()

    # ----- permisos -----
    def _requerir_admin(self, accion):
        if self.rol != ROL_ADMIN:
            raise PermissionError(f"Solo los administradores pueden {accion}")

    # ----- esquema -----
    _SQL_PRODUCTOS = '''
        CREATE TABLE {nombre} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cantidad INTEGER NOT NULL,
            precio INTEGER NOT NULL,
            fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    '''

    def migrar_precios_a_centavos(self):
        """Bases antiguas guardaban el precio como TEXT: se convierte a centavos (INTEGER)."""
        info = {f["name"]: (f["type"] or "").upper()
                for f in self.conn.execute("PRAGMA table_info(productos)")}
        if info.get("precio") != "TEXT":
            return
        if self.db_name != ":memory:" and os.path.exists(self.db_name):
            shutil.copy2(self.db_name, self.db_name + ".bak_pre_centavos")
        filas = self.conn.execute(
            "SELECT id, nombre, cantidad, precio, fecha_registro FROM productos").fetchall()
        try:
            self.conn.execute("BEGIN")
            self.conn.execute(self._SQL_PRODUCTOS.format(nombre="productos_nueva"))
            for f in filas:
                try:
                    centavos = a_centavos(f["precio"])
                except ValueError:
                    centavos = 0
                self.conn.execute(
                    "INSERT INTO productos_nueva (id, nombre, cantidad, precio, fecha_registro) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (f["id"], f["nombre"], f["cantidad"], centavos, f["fecha_registro"]))
            self.conn.execute("DROP TABLE productos")
            self.conn.execute("ALTER TABLE productos_nueva RENAME TO productos")
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def crear_tabla(self):
        with self.conn:
            self.conn.execute(self._SQL_PRODUCTOS.format(nombre="IF NOT EXISTS productos"))

    def crear_tabla_historial(self):
        with self.conn:
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS historial (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    producto_id INTEGER,
                    nombre_producto TEXT,
                    accion TEXT,
                    cantidad_anterior INTEGER,
                    cantidad_nueva INTEGER,
                    precio_anterior TEXT,
                    precio_nuevo TEXT,
                    usuario TEXT,
                    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
        columnas = {f["name"] for f in self.conn.execute("PRAGMA table_info(historial)")}
        with self.conn:
            for col in ("nombre_producto", "usuario"):
                if col not in columnas:
                    self.conn.execute(f"ALTER TABLE historial ADD COLUMN {col} TEXT")

    # ----- historial -----
    def registrar_historial(self, producto_id, nombre, accion, cantidad_anterior=None,
                            cantidad_nueva=None, precio_anterior=None, precio_nuevo=None):
        """Registra un cambio. NO hace commit: se llama dentro de la transacción de quien modifica."""
        fmt = lambda c: formatear_precio(c) if c is not None else None
        self.conn.execute('''
            INSERT INTO historial (producto_id, nombre_producto, accion, cantidad_anterior,
                                   cantidad_nueva, precio_anterior, precio_nuevo, usuario)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (producto_id, nombre, accion, cantidad_anterior, cantidad_nueva,
              fmt(precio_anterior), fmt(precio_nuevo), self.usuario))

    def obtener_historial(self, producto_id=None):
        columnas = ("producto_id, nombre_producto, accion, cantidad_anterior, cantidad_nueva, "
                    "precio_anterior, precio_nuevo, usuario, datetime(fecha, 'localtime') AS fecha")
        if producto_id:
            return self.conn.execute(
                f"SELECT {columnas} FROM historial WHERE producto_id = ? ORDER BY id DESC",
                (producto_id,)).fetchall()
        return self.conn.execute(
            f"SELECT {columnas} FROM historial ORDER BY id DESC LIMIT 200").fetchall()

    # ----- consultas -----
    _COLUMNAS = "id, nombre, cantidad, precio, datetime(fecha_registro, 'localtime') AS fecha_registro"

    def obtener_productos(self):
        return self.conn.execute(f"SELECT {self._COLUMNAS} FROM productos ORDER BY id").fetchall()

    def obtener_producto(self, id_producto):
        return self.conn.execute(f"SELECT {self._COLUMNAS} FROM productos WHERE id = ?",
                                 (id_producto,)).fetchone()

    def buscar_producto(self, nombre):
        patron = nombre.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self.conn.execute(
            f"SELECT {self._COLUMNAS} FROM productos WHERE nombre LIKE ? ESCAPE '\\' ORDER BY id",
            (f"%{patron}%",)).fetchall()

    def obtener_productos_bajo_stock(self, limite=LIMITE_BAJO_STOCK):
        return self.conn.execute(
            f"SELECT {self._COLUMNAS} FROM productos WHERE cantidad <= ? ORDER BY cantidad, id",
            (limite,)).fetchall()

    def obtener_estadisticas(self):
        """(total de productos, valor total del inventario en centavos)"""
        f = self.conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(cantidad * precio), 0) AS total FROM productos"
        ).fetchone()
        return f["n"], f["total"]

    def obtener_top_cantidad(self, n=10):
        return self.conn.execute(
            "SELECT nombre, cantidad FROM productos ORDER BY cantidad DESC, id LIMIT ?", (n,)).fetchall()

    def obtener_top_valor(self, n=5):
        return self.conn.execute(
            "SELECT nombre, cantidad * precio AS valor FROM productos "
            "WHERE cantidad * precio > 0 ORDER BY valor DESC, id LIMIT ?", (n,)).fetchall()

    def _nombres_existentes(self):
        return {f["nombre"].casefold() for f in self.conn.execute("SELECT nombre FROM productos")}

    # ----- modificaciones -----
    def agregar_producto(self, producto):
        if producto.nombre.casefold() in self._nombres_existentes():
            raise ValueError(f"Ya existe un producto llamado '{producto.nombre}'")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO productos (nombre, cantidad, precio) VALUES (?, ?, ?)",
                (producto.nombre, producto.cantidad, producto.precio_centavos))
            self.registrar_historial(cur.lastrowid, producto.nombre, "CREACIÓN",
                                     cantidad_nueva=producto.cantidad,
                                     precio_nuevo=producto.precio_centavos)
        return True

    def eliminar_producto(self, id_producto):
        self._requerir_admin("eliminar productos")
        producto = self.obtener_producto(id_producto)
        if not producto:
            return False, None
        with self.conn:
            self.registrar_historial(id_producto, producto["nombre"], "ELIMINACIÓN",
                                     cantidad_anterior=producto["cantidad"],
                                     precio_anterior=producto["precio"])
            self.conn.execute("DELETE FROM productos WHERE id = ?", (id_producto,))
        return True, producto["nombre"]

    def actualizar_cantidad(self, id_producto, nueva_cantidad):
        nueva_cantidad = validar_cantidad(nueva_cantidad)
        producto = self.obtener_producto(id_producto)
        if not producto:
            return False, None, None, None
        with self.conn:
            self.registrar_historial(id_producto, producto["nombre"], "ACTUALIZACIÓN CANTIDAD",
                                     cantidad_anterior=producto["cantidad"],
                                     cantidad_nueva=nueva_cantidad)
            self.conn.execute("UPDATE productos SET cantidad = ? WHERE id = ?",
                              (nueva_cantidad, id_producto))
        return True, producto["nombre"], producto["cantidad"], nueva_cantidad

    def actualizar_precio(self, id_producto, nuevo_precio):
        self._requerir_admin("cambiar precios")
        nuevo = a_centavos(nuevo_precio)
        producto = self.obtener_producto(id_producto)
        if not producto:
            return False, None, None, None
        with self.conn:
            self.registrar_historial(id_producto, producto["nombre"], "ACTUALIZACIÓN PRECIO",
                                     precio_anterior=producto["precio"], precio_nuevo=nuevo)
            self.conn.execute("UPDATE productos SET precio = ? WHERE id = ?", (nuevo, id_producto))
        return True, producto["nombre"], producto["precio"], nuevo

    def cambiar_nombre(self, id_producto, nuevo_nombre):
        """Cambia el nombre de un producto (permitido a todos los roles).
        Devuelve (éxito, nombre_anterior, nombre_nuevo)."""
        nuevo_nombre = str(nuevo_nombre).strip()
        if not nuevo_nombre:
            raise ValueError("el nombre del producto es obligatorio")
        producto = self.obtener_producto(id_producto)
        if not producto:
            return False, None, None
        if nuevo_nombre == producto["nombre"]:
            raise ValueError("El nuevo nombre es igual al actual")
        # Se compara contra los demás productos (así se permite corregir solo mayúsculas/minúsculas)
        otros = {f["nombre"].casefold() for f in
                 self.conn.execute("SELECT nombre FROM productos WHERE id != ?", (id_producto,))}
        if nuevo_nombre.casefold() in otros:
            raise ValueError(f"Ya existe un producto llamado '{nuevo_nombre}'")
        with self.conn:
            self.registrar_historial(id_producto, f"{producto['nombre']} → {nuevo_nombre}",
                                     "CAMBIO DE NOMBRE")
            self.conn.execute("UPDATE productos SET nombre = ? WHERE id = ?",
                              (nuevo_nombre, id_producto))
        return True, producto["nombre"], nuevo_nombre

    # ----- exportar / importar -----
    def exportar_csv(self, filename):
        productos = self.obtener_productos()
        with open(filename, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["ID", "Nombre", "Cantidad", "Precio", "Fecha Registro"])
            for p in productos:
                writer.writerow([p["id"], p["nombre"], p["cantidad"],
                                 formatear_precio(p["precio"]), p["fecha_registro"]])
        return True

    def exportar_json(self, filename):
        data = [{
            "id": p["id"],
            "nombre": p["nombre"],
            "cantidad": p["cantidad"],
            "precio": formatear_precio(p["precio"]),
            "fecha_registro": p["fecha_registro"],
        } for p in self.obtener_productos()]
        with open(filename, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
        return True

    def importar_csv(self, filename):
        """Importa Nombre, Cantidad y Precio. Todo o nada: si alguna fila es inválida no se importa nada.
        Los productos cuyo nombre ya existe se omiten. Devuelve (importados, omitidos)."""
        self._requerir_admin("importar productos")
        with open(filename, "r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            campos = {(c or "").strip().lower(): c for c in (reader.fieldnames or [])}
            faltan = {"nombre", "cantidad", "precio"} - campos.keys()
            if faltan:
                raise ValueError("Al CSV le faltan las columnas: " + ", ".join(sorted(faltan)))
            validas, errores = [], []
            for n, fila in enumerate(reader, start=2):
                try:
                    validas.append(Producto(fila[campos["nombre"]] or "",
                                            fila[campos["cantidad"]] or "",
                                            fila[campos["precio"]] or ""))
                except ValueError as e:
                    errores.append(f"Fila {n}: {e}")
        if errores:
            detalle = "\n".join(errores[:10])
            if len(errores) > 10:
                detalle += f"\n... y {len(errores) - 10} errores más"
            raise ValueError("No se importó nada. Corrija estos errores:\n" + detalle)

        existentes = self._nombres_existentes()
        importados = omitidos = 0
        with self.conn:
            for p in validas:
                if p.nombre.casefold() in existentes:
                    omitidos += 1
                    continue
                cur = self.conn.execute(
                    "INSERT INTO productos (nombre, cantidad, precio) VALUES (?, ?, ?)",
                    (p.nombre, p.cantidad, p.precio_centavos))
                self.registrar_historial(cur.lastrowid, p.nombre, "CREACIÓN (IMPORTACIÓN)",
                                         cantidad_nueva=p.cantidad, precio_nuevo=p.precio_centavos)
                existentes.add(p.nombre.casefold())
                importados += 1
        return importados, omitidos

    def generar_reporte_pdf(self, filename):
        doc = SimpleDocTemplate(filename, pagesize=letter)
        story = []

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'],
                                     fontSize=24, textColor=colors.HexColor('#1a3a6b'))

        story.append(Paragraph("Reporte de Inventario", title_style))
        story.append(Spacer(1, 0.3 * inch))
        story.append(Paragraph(f"Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
        story.append(Spacer(1, 0.3 * inch))

        productos = self.obtener_productos()
        data = [['ID', 'Producto', 'Cantidad', 'Precio']]
        for p in productos:
            data.append([str(p["id"]), p["nombre"], str(p["cantidad"]),
                         f"${formatear_precio(p['precio'], True)}"])

        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a3a6b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        story.append(table)
        story.append(Spacer(1, 0.3 * inch))

        total_productos, total_valor = self.obtener_estadisticas()
        story.append(Paragraph(
            f"Total de productos: {total_productos} | Valor total: ${formatear_precio(total_valor, True)}",
            styles['Normal']))

        doc.build(story)
        return True

    def cerrar_conexion(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass


# ---------------------------------------------------------------------------
# Interfaz: login
# ---------------------------------------------------------------------------
class LoginWindow:
    def __init__(self, root, on_success):
        self.root = root
        self.on_success = on_success
        self.sistema_usuarios = SistemaUsuarios()

        self.root.title("Login - Sistema de Inventario")
        self.root.geometry("500x450")
        self.root.resizable(False, False)
        self.root.configure(bg='#1a3a6b')
        self.root.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.center_window()
        self.setup_ui()

    def center_window(self):
        self.root.update_idletasks()
        width = 500
        height = 450
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def cerrar(self):
        self.sistema_usuarios.cerrar_conexion()
        self.root.destroy()

    def setup_ui(self):
        main_frame = tk.Frame(self.root, bg='#1a3a6b')
        main_frame.pack(expand=True, fill=tk.BOTH, padx=30, pady=30)

        tk.Label(main_frame, text="SISTEMA DE INVENTARIO",
                 font=('Arial', 22, 'bold'), bg='#1a3a6b', fg='white').pack(pady=(0, 10))
        tk.Label(main_frame, text="Iniciar Sesión",
                 font=('Arial', 14), bg='#1a3a6b', fg='#ffd700').pack(pady=(0, 30))

        form_frame = tk.Frame(main_frame, bg='white', relief=tk.RAISED, bd=2)
        form_frame.pack(pady=10, padx=20, fill=tk.BOTH, expand=True)

        inner_frame = tk.Frame(form_frame, bg='white', padx=30, pady=30)
        inner_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(inner_frame, text="USUARIO", font=('Arial', 11, 'bold'),
                 bg='white', fg='#1a3a6b').pack(pady=(10, 5))
        self.username_entry = tk.Entry(inner_frame, font=('Arial', 12), width=30,
                                       relief=tk.SOLID, bd=1)
        self.username_entry.pack(pady=5, ipady=8)

        tk.Label(inner_frame, text="CONTRASEÑA", font=('Arial', 11, 'bold'),
                 bg='white', fg='#1a3a6b').pack(pady=(10, 5))
        self.password_entry = tk.Entry(inner_frame, font=('Arial', 12), width=30,
                                       relief=tk.SOLID, bd=1, show="●")
        self.password_entry.pack(pady=5, ipady=8)

        button_frame = tk.Frame(inner_frame, bg='white')
        button_frame.pack(pady=20)

        tk.Button(button_frame, text="INICIAR SESIÓN", command=self.login,
                  bg='#ffd700', fg='#1a3a6b', font=('Arial', 12, 'bold'),
                  padx=30, pady=8, relief=tk.RAISED, bd=2,
                  cursor='hand2').pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="LIMPIAR", command=self.clear_fields,
                  bg='#6c757d', fg='white', font=('Arial', 12, 'bold'),
                  padx=30, pady=8, relief=tk.RAISED, bd=2,
                  cursor='hand2').pack(side=tk.LEFT, padx=5)

        # La pista de credenciales solo aparece mientras el admin siga con la clave por defecto
        if self.sistema_usuarios.admin_usa_clave_por_defecto():
            info_frame = tk.Frame(inner_frame, bg='white', relief=tk.SUNKEN, bd=1)
            info_frame.pack(fill=tk.X, pady=15)
            tk.Label(info_frame,
                     text="💡 Primer inicio:\nUsuario: admin | Contraseña: admin123\n"
                          "(se le pedirá cambiarla)",
                     font=('Arial', 9), bg='#f8f9fa', fg='#666',
                     justify=tk.CENTER, padx=15, pady=10).pack()

        self.username_entry.bind('<Return>', lambda event: self.login())
        self.password_entry.bind('<Return>', lambda event: self.login())
        self.username_entry.focus()

    def clear_fields(self):
        self.username_entry.delete(0, tk.END)
        self.password_entry.delete(0, tk.END)
        self.username_entry.focus()

    def _forzar_cambio_password(self, username):
        """Obliga a reemplazar la clave por defecto. Devuelve True si se cambió."""
        while True:
            nueva = simpledialog.askstring(
                "Cambio obligatorio",
                f"Por seguridad, defina una nueva contraseña (mínimo {MIN_PASSWORD} caracteres):",
                show='*', parent=self.root)
            if nueva is None:
                return False
            error = validar_password_nueva(nueva)
            if error:
                messagebox.showerror("Error", error, parent=self.root)
                continue
            confirmar = simpledialog.askstring("Cambio obligatorio", "Repita la nueva contraseña:",
                                               show='*', parent=self.root)
            if confirmar is None:
                return False
            if confirmar != nueva:
                messagebox.showerror("Error", "Las contraseñas no coinciden", parent=self.root)
                continue
            self.sistema_usuarios.cambiar_password(username, nueva)
            messagebox.showinfo("Listo", "Contraseña actualizada", parent=self.root)
            return True

    def login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()

        if not username or not password:
            messagebox.showerror("Error", "Por favor ingrese usuario y contraseña")
            return

        usuario = self.sistema_usuarios.verificar_usuario(username, password)
        if not usuario:
            messagebox.showerror("Error", "Usuario o contraseña incorrectos")
            self.password_entry.delete(0, tk.END)
            self.password_entry.focus()
            return

        if password == CLAVE_POR_DEFECTO:
            if not self._forzar_cambio_password(usuario["username"]):
                messagebox.showwarning("Aviso", "Debe cambiar la contraseña por defecto para continuar")
                self.password_entry.delete(0, tk.END)
                return

        # Se registra la sesión y se cierra el login ANTES de abrir la aplicación principal
        self.on_success(usuario["username"], usuario["rol"])
        self.cerrar()


# ---------------------------------------------------------------------------
# Interfaz: aplicación principal
# ---------------------------------------------------------------------------
class InventarioApp:
    def __init__(self, root, username, rol):
        self.root = root
        self.username = username
        self.rol = rol
        self.es_admin = (rol == ROL_ADMIN)
        self.root.title(f"Sistema de Inventario - Usuario: {username} ({rol})")
        self.root.geometry("1400x800")
        self.root.configure(bg='#f0f0f0')
        self.root.protocol("WM_DELETE_WINDOW", self.salir)

        self.center_window()
        self.setup_styles()
        self.inventario = Inventario(usuario=username, rol=rol)
        self.figura = None
        self.canvas = None
        self.setup_ui()
        self.actualizar_tabla()          # también dibuja el gráfico

    def center_window(self):
        self.root.update_idletasks()
        width = 1400
        height = 800
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')

    def _error(self, e):
        """Muestra un error legible según su tipo."""
        if isinstance(e, PermissionError):
            messagebox.showerror("Permiso denegado", str(e))
        elif isinstance(e, ValueError):
            messagebox.showerror("Dato inválido", str(e))
        elif isinstance(e, sqlite3.Error):
            messagebox.showerror("Error de base de datos", str(e))
        elif isinstance(e, OSError):
            messagebox.showerror("Error de archivo", str(e))
        else:
            raise e

    def setup_ui(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        solo_admin = tk.NORMAL if self.es_admin else tk.DISABLED

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Archivo", menu=file_menu)
        file_menu.add_command(label="Exportar a CSV", command=self.exportar_csv)
        file_menu.add_command(label="Exportar a JSON", command=self.exportar_json)
        file_menu.add_command(label="Importar CSV", command=self.importar_csv, state=solo_admin)
        file_menu.add_command(label="Generar Reporte PDF", command=self.generar_reporte_pdf)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self.salir)

        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Herramientas", menu=tools_menu)
        tools_menu.add_command(label="Productos con Bajo Stock", command=self.mostrar_bajo_stock)
        tools_menu.add_command(label="Ver Historial", command=self.mostrar_historial)
        tools_menu.add_command(label="Cambiar mi contraseña", command=self.cambiar_mi_password)
        if self.es_admin:
            tools_menu.add_separator()
            tools_menu.add_command(label="Administrar Usuarios", command=self.administrar_usuarios)

        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Ayuda", menu=help_menu)
        help_menu.add_command(label="Acerca de", command=self.acerca_de)

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        title_frame = tk.Frame(main_frame, bg='#1a3a6b', height=70)
        title_frame.pack(fill=tk.X, pady=(0, 10))
        title_frame.pack_propagate(False)
        tk.Label(title_frame, text="SISTEMA DE INVENTARIO",
                 font=('Arial', 22, 'bold'), bg='#1a3a6b', fg='white').pack(expand=True)

        button_frame = tk.Frame(main_frame, bg='#f0f0f0')
        button_frame.pack(fill=tk.X, pady=10)

        # (texto, comando, color, requiere administrador)
        buttons = [
            ("➕ Agregar Producto", self.agregar_producto, '#28a745', False),
            ("📊 Editar Cantidad", self.editar_cantidad, '#17a2b8', False),
            ("✏️ Cambiar Nombre", self.cambiar_nombre, '#fd7e14', False),
            ("💰 Editar Precio", self.editar_precio, '#17a2b8', True),
            ("❌ Eliminar Producto", self.eliminar_producto, '#dc3545', True),
            ("🔍 Buscar", self.buscar_producto, '#ffc107', False),
            ("🔄 Actualizar", self.actualizar_tabla, '#007bff', False),
            ("📈 Ver Gráfico", self.mostrar_grafico, '#6f42c1', False),
        ]

        for text, command, color, requiere_admin in buttons:
            if requiere_admin and not self.es_admin:
                continue          # el rol "usuario" no ve estos botones
            btn = tk.Button(button_frame, text=text, command=command,
                            bg=color, fg='white',
                            font=('Arial', 10, 'bold'), padx=15, pady=5,
                            relief=tk.RAISED, bd=2, cursor='hand2')
            btn.pack(side=tk.LEFT, padx=5)

        search_frame = tk.Frame(main_frame, bg='#f0f0f0')
        search_frame.pack(fill=tk.X, pady=5)

        tk.Label(search_frame, text="Buscar producto:", bg='#f0f0f0',
                 font=('Arial', 11, 'bold')).pack(side=tk.LEFT, padx=5)
        self.search_entry = tk.Entry(search_frame, width=40, font=('Arial', 11))
        self.search_entry.pack(side=tk.LEFT, padx=5)
        self.search_entry.bind('<Return>', lambda event: self.buscar_producto())

        content_frame = tk.Frame(main_frame, bg='#f0f0f0')
        content_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        table_frame = tk.Frame(content_frame, bg='white', relief=tk.RAISED, bd=1)
        table_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))

        scrollbar_y = tk.Scrollbar(table_frame)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)

        scrollbar_x = tk.Scrollbar(table_frame, orient=tk.HORIZONTAL)
        scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)

        self.tree = ttk.Treeview(table_frame, columns=("ID", "Producto", "Cantidad", "Precio"),
                                 show="headings", yscrollcommand=scrollbar_y.set,
                                 xscrollcommand=scrollbar_x.set, height=20)
        for col in ("ID", "Producto", "Cantidad", "Precio"):
            self.tree.heading(col, text=col)
        self.tree.column("ID", width=60, anchor=tk.CENTER)
        self.tree.column("Producto", width=350)
        self.tree.column("Cantidad", width=100, anchor=tk.CENTER)
        self.tree.column("Precio", width=120, anchor=tk.CENTER)
        self.tree.tag_configure('bajo', foreground='#c82333')    # stock bajo en rojo
        self.tree.pack(fill=tk.BOTH, expand=True)

        scrollbar_y.config(command=self.tree.yview)
        scrollbar_x.config(command=self.tree.xview)

        self.graph_frame = tk.Frame(content_frame, bg='white', relief=tk.RAISED, bd=1)
        self.graph_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))

        stats_frame = tk.Frame(main_frame, bg='#1a3a6b', height=50)
        stats_frame.pack(fill=tk.X, pady=(10, 0))
        stats_frame.pack_propagate(False)

        self.stats_label = tk.Label(stats_frame, text="", font=('Arial', 12, 'bold'),
                                    bg='#1a3a6b', fg='white')
        self.stats_label.pack(expand=True)

        self.tree.bind('<Double-Button-1>', self.on_double_click)

    # ----- tabla y gráfico -----
    def _llenar_tabla(self, productos):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for p in productos:
            tags = ('bajo',) if p["cantidad"] <= LIMITE_BAJO_STOCK else ()
            # iid = id del producto: así nunca dependemos del texto mostrado en la tabla
            self.tree.insert("", tk.END, iid=str(p["id"]), tags=tags,
                             values=(p["id"], p["nombre"], p["cantidad"],
                                     f"${formatear_precio(p['precio'], True)}"))

    def actualizar_tabla(self):
        try:
            self._llenar_tabla(self.inventario.obtener_productos())
            total_productos, total_valor = self.inventario.obtener_estadisticas()
        except sqlite3.Error as e:
            self._error(e)
            return
        self.stats_label.config(
            text=f"📦 Total de productos: {total_productos} | "
                 f"💰 Valor total: ${formatear_precio(total_valor, True)}")
        self.actualizar_grafico()

    def actualizar_grafico(self):
        if self.canvas:
            self.canvas.get_tk_widget().destroy()
            self.canvas = None
        self.figura = None

        top_cantidad = self.inventario.obtener_top_cantidad(10)
        if not top_cantidad:
            return
        top_valor = self.inventario.obtener_top_valor(5)

        # Figure (sin pyplot) no queda registrada globalmente: no hay fuga de memoria al refrescar
        fig = Figure(figsize=(8, 4))
        fig.patch.set_facecolor('#1a3a6b')
        ax1, ax2 = fig.subplots(1, 2)

        azules = ['#08306b', '#08519c', '#2171b5', '#4292c6', '#6baed6',
                  '#7db8e0', '#9ecae1', '#b3d3ea', '#c6dbef', '#d6e6f4']
        nombres = [f["nombre"][:15] for f in top_cantidad]
        cantidades = [f["cantidad"] for f in top_cantidad]
        posiciones = list(range(len(nombres)))
        ax1.bar(posiciones, cantidades, color=azules[:len(nombres)], edgecolor='#1a3a6b', linewidth=2)
        ax1.set_xticks(posiciones)
        ax1.set_xticklabels(nombres, rotation=45, ha='right')
        ax1.set_title('Top 10 Productos por Cantidad', color='white', fontsize=10, fontweight='bold')
        ax1.set_xlabel('Productos', color='white', fontsize=8)
        ax1.set_ylabel('Cantidad', color='white', fontsize=8)
        ax1.tick_params(colors='white', labelsize=8)

        ax2.set_title('Distribución de Valor (Top 5)', color='white', fontsize=10, fontweight='bold')
        if top_valor:
            colores_pie = ['#ffd700', '#ffed4a', '#fff5b8', '#ffeaa7', '#fdcb6e']
            valores = [f["valor"] for f in top_valor]
            etiquetas = [f["nombre"][:15] for f in top_valor]
            _, textos, autotextos = ax2.pie(valores, labels=etiquetas, autopct='%1.1f%%',
                                            colors=colores_pie[:len(valores)])
            for t in textos:            # las etiquetas quedan fuera del círculo, sobre fondo azul
                t.set_color('white')
                t.set_fontsize(8)
            for t in autotextos:
                t.set_color('#1a3a6b')
                t.set_fontsize(8)
                t.set_fontweight('bold')
        else:
            ax2.axis('off')
            ax2.text(0.5, 0.5, 'Sin valor para mostrar', color='white',
                     ha='center', va='center', transform=ax2.transAxes)

        fig.tight_layout()
        self.figura = fig
        self.canvas = FigureCanvasTkAgg(fig, self.graph_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def mostrar_grafico(self):
        self.actualizar_grafico()
        messagebox.showinfo("Información", "Gráfico actualizado en el panel derecho")

    # ----- operaciones sobre productos -----
    def _producto_seleccionado(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Advertencia", "Seleccione un producto")
            return None
        producto = self.inventario.obtener_producto(int(seleccion[0]))
        if producto is None:
            messagebox.showwarning("Advertencia", "El producto ya no existe")
            self.actualizar_tabla()
        return producto

    def agregar_producto(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Agregar Producto")
        dialog.geometry("450x350")
        dialog.configure(bg='#f0f0f0')
        dialog.transient(self.root)
        dialog.grab_set()

        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f"+{x}+{y}")

        tk.Label(dialog, text="Agregar Nuevo Producto", font=('Arial', 16, 'bold'),
                 bg='#1a3a6b', fg='white').pack(fill=tk.X, pady=10)

        frame = tk.Frame(dialog, bg='white', padx=30, pady=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        tk.Label(frame, text="Nombre del producto:", font=('Arial', 11), bg='white').grid(row=0, column=0, sticky=tk.W, pady=10)
        nombre_entry = tk.Entry(frame, width=30, font=('Arial', 11))
        nombre_entry.grid(row=0, column=1, pady=10, padx=10)

        tk.Label(frame, text="Cantidad:", font=('Arial', 11), bg='white').grid(row=1, column=0, sticky=tk.W, pady=10)
        cantidad_entry = tk.Entry(frame, width=30, font=('Arial', 11))
        cantidad_entry.grid(row=1, column=1, pady=10, padx=10)

        tk.Label(frame, text="Precio:", font=('Arial', 11), bg='white').grid(row=2, column=0, sticky=tk.W, pady=10)
        precio_entry = tk.Entry(frame, width=30, font=('Arial', 11))
        precio_entry.grid(row=2, column=1, pady=10, padx=10)
        nombre_entry.focus()

        def guardar():
            if not (nombre_entry.get().strip() and cantidad_entry.get().strip() and precio_entry.get().strip()):
                messagebox.showerror("Error", "Todos los campos son obligatorios", parent=dialog)
                return
            try:
                producto = Producto(nombre_entry.get(), cantidad_entry.get(), precio_entry.get())
                self.inventario.agregar_producto(producto)
            except (ValueError, sqlite3.Error) as e:
                messagebox.showerror("Error", str(e), parent=dialog)
                return
            self.actualizar_tabla()
            messagebox.showinfo("Éxito", f"Producto '{producto.nombre}' agregado exitosamente", parent=dialog)
            dialog.destroy()

        button_frame = tk.Frame(dialog, bg='#f0f0f0')
        button_frame.pack(pady=20)

        tk.Button(button_frame, text="Guardar", command=guardar,
                  bg='#28a745', fg='white', font=('Arial', 11, 'bold'),
                  padx=20, pady=5, cursor='hand2').pack(side=tk.LEFT, padx=10)
        tk.Button(button_frame, text="Cancelar", command=dialog.destroy,
                  bg='#dc3545', fg='white', font=('Arial', 11, 'bold'),
                  padx=20, pady=5, cursor='hand2').pack(side=tk.LEFT, padx=10)

    def eliminar_producto(self):
        producto = self._producto_seleccionado()
        if not producto:
            return
        if messagebox.askyesno("Confirmar", f"¿Eliminar '{producto['nombre']}'?"):
            try:
                exito, nombre = self.inventario.eliminar_producto(producto["id"])
            except (PermissionError, sqlite3.Error) as e:
                self._error(e)
                return
            if exito:
                self.actualizar_tabla()
                messagebox.showinfo("Éxito", f"Producto '{nombre}' eliminado")

    def editar_cantidad(self):
        producto = self._producto_seleccionado()
        if not producto:
            return
        nueva_cantidad = simpledialog.askinteger(
            "Editar Cantidad",
            f"Producto: {producto['nombre']}\nCantidad actual: {producto['cantidad']}\n\nNueva cantidad:",
            minvalue=0, maxvalue=MAX_CANTIDAD, parent=self.root)
        if nueva_cantidad is None:
            return
        try:
            exito, _, _, nueva = self.inventario.actualizar_cantidad(producto["id"], nueva_cantidad)
        except (ValueError, sqlite3.Error) as e:
            self._error(e)
            return
        if exito:
            self.actualizar_tabla()
            messagebox.showinfo("Éxito", f"Cantidad actualizada a {nueva}")

    def editar_precio(self):
        producto = self._producto_seleccionado()
        if not producto:
            return
        nuevo_precio = simpledialog.askfloat(
            "Editar Precio",
            f"Producto: {producto['nombre']}\n"
            f"Precio actual: ${formatear_precio(producto['precio'], True)}\n\nNuevo precio:",
            minvalue=0, parent=self.root)
        if nuevo_precio is None:
            return
        try:
            exito, _, _, nuevo = self.inventario.actualizar_precio(producto["id"], nuevo_precio)
        except (PermissionError, ValueError, sqlite3.Error) as e:
            self._error(e)
            return
        if exito:
            self.actualizar_tabla()
            messagebox.showinfo("Éxito", f"Precio actualizado a ${formatear_precio(nuevo, True)}")

    def cambiar_nombre(self):
        producto = self._producto_seleccionado()
        if not producto:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Cambiar Nombre")
        dialog.geometry("480x330")
        dialog.configure(bg='#f0f0f0')
        dialog.transient(self.root)
        dialog.grab_set()

        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f"+{x}+{y}")

        tk.Label(dialog, text="Cambiar Nombre del Producto", font=('Arial', 16, 'bold'),
                 bg='#1a3a6b', fg='white').pack(fill=tk.X, pady=10)

        frame = tk.Frame(dialog, bg='white', padx=30, pady=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        tk.Label(frame, text="Nombre actual:", font=('Arial', 11), bg='white').grid(
            row=0, column=0, sticky=tk.W, pady=10)
        tk.Label(frame, text=producto["nombre"], font=('Arial', 11, 'bold'), bg='white',
                 fg='#1a3a6b', wraplength=220, justify=tk.LEFT).grid(
            row=0, column=1, sticky=tk.W, pady=10, padx=10)

        tk.Label(frame, text="Nuevo nombre:", font=('Arial', 11), bg='white').grid(
            row=1, column=0, sticky=tk.W, pady=10)
        nombre_entry = tk.Entry(frame, width=28, font=('Arial', 11))
        nombre_entry.grid(row=1, column=1, pady=10, padx=10)
        nombre_entry.insert(0, producto["nombre"])
        nombre_entry.select_range(0, tk.END)
        nombre_entry.focus()

        def guardar():
            try:
                exito, anterior, nuevo = self.inventario.cambiar_nombre(
                    producto["id"], nombre_entry.get())
            except (ValueError, sqlite3.Error) as e:
                messagebox.showerror("Error", str(e), parent=dialog)
                return
            if not exito:
                messagebox.showwarning("Advertencia", "El producto ya no existe", parent=dialog)
            else:
                messagebox.showinfo("Éxito", f"'{anterior}' ahora se llama '{nuevo}'", parent=dialog)
            dialog.destroy()
            self.actualizar_tabla()

        nombre_entry.bind('<Return>', lambda event: guardar())

        button_frame = tk.Frame(dialog, bg='#f0f0f0')
        button_frame.pack(pady=10)

        tk.Button(button_frame, text="Guardar", command=guardar,
                  bg='#28a745', fg='white', font=('Arial', 11, 'bold'),
                  padx=20, pady=5, cursor='hand2').pack(side=tk.LEFT, padx=10)
        tk.Button(button_frame, text="Cancelar", command=dialog.destroy,
                  bg='#dc3545', fg='white', font=('Arial', 11, 'bold'),
                  padx=20, pady=5, cursor='hand2').pack(side=tk.LEFT, padx=10)

    def buscar_producto(self):
        busqueda = self.search_entry.get().strip()
        if not busqueda:
            self.actualizar_tabla()
            return
        productos = self.inventario.buscar_producto(busqueda)
        if productos:
            self._llenar_tabla(productos)
            self.stats_label.config(text=f"Resultados: {len(productos)} productos encontrados")
        else:
            messagebox.showinfo("Información", f"No se encontraron productos con '{busqueda}'")
            self.actualizar_tabla()

    # ----- exportar / importar -----
    def exportar_csv(self):
        filename = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if filename:
            try:
                self.inventario.exportar_csv(filename)
                messagebox.showinfo("Éxito", f"Inventario exportado a {filename}")
            except (OSError, sqlite3.Error) as e:
                self._error(e)

    def exportar_json(self):
        filename = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON files", "*.json")])
        if filename:
            try:
                self.inventario.exportar_json(filename)
                messagebox.showinfo("Éxito", f"Inventario exportado a {filename}")
            except (OSError, sqlite3.Error) as e:
                self._error(e)

    def importar_csv(self):
        filename = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if not filename:
            return
        try:
            importados, omitidos = self.inventario.importar_csv(filename)
        except (PermissionError, ValueError, OSError, UnicodeDecodeError, sqlite3.Error) as e:
            if isinstance(e, UnicodeDecodeError):
                e = ValueError("El archivo no está en formato UTF-8")
            self._error(e)
            return
        self.actualizar_tabla()
        mensaje = f"Importación completada: {importados} productos agregados"
        if omitidos:
            mensaje += f"\n{omitidos} omitidos por tener un nombre que ya existe"
        messagebox.showinfo("Éxito", mensaje)

    def generar_reporte_pdf(self):
        filename = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")])
        if filename:
            try:
                self.inventario.generar_reporte_pdf(filename)
                messagebox.showinfo("Éxito", f"Reporte PDF generado: {filename}")
            except (OSError, sqlite3.Error) as e:
                self._error(e)

    # ----- herramientas -----
    def mostrar_bajo_stock(self):
        productos = self.inventario.obtener_productos_bajo_stock()
        if productos:
            mensaje = f"⚠️ Productos con bajo stock (≤{LIMITE_BAJO_STOCK} unidades):\n\n"
            for p in productos:
                mensaje += f"• {p['nombre']}: {p['cantidad']} unidades\n"
            messagebox.showwarning("Alerta de Stock", mensaje)
        else:
            messagebox.showinfo("Información", "No hay productos con bajo stock")

    def mostrar_historial(self):
        historial = self.inventario.obtener_historial()

        dialog = tk.Toplevel(self.root)
        dialog.title("Historial de Cambios")
        dialog.geometry("1100x500")
        dialog.configure(bg='#f0f0f0')

        frame = tk.Frame(dialog, bg='white')
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        scrollbar = tk.Scrollbar(frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        columnas = (("ID Producto", 80), ("Producto", 170), ("Acción", 170), ("Cant. Ant.", 80),
                    ("Cant. Nueva", 90), ("Precio Ant.", 90), ("Precio Nuevo", 90),
                    ("Usuario", 100), ("Fecha", 160))
        tree = ttk.Treeview(frame, columns=[c for c, _ in columnas], show="headings",
                            yscrollcommand=scrollbar.set)
        for nombre, ancho in columnas:
            tree.heading(nombre, text=nombre)
            tree.column(nombre, width=ancho)
        tree.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=tree.yview)

        for h in historial:
            tree.insert("", tk.END, values=tuple("" if v is None else v for v in tuple(h)))

    def cambiar_mi_password(self):
        actual = simpledialog.askstring("Cambiar contraseña", "Contraseña actual:", show='*', parent=self.root)
        if actual is None:
            return
        sistema = SistemaUsuarios()
        try:
            if not sistema.verificar_usuario(self.username, actual):
                messagebox.showerror("Error", "La contraseña actual es incorrecta")
                return
            nueva = simpledialog.askstring(
                "Cambiar contraseña", f"Nueva contraseña (mínimo {MIN_PASSWORD} caracteres):",
                show='*', parent=self.root)
            if nueva is None:
                return
            error = validar_password_nueva(nueva)
            if error:
                messagebox.showerror("Error", error)
                return
            confirmar = simpledialog.askstring("Cambiar contraseña", "Repita la nueva contraseña:",
                                               show='*', parent=self.root)
            if confirmar != nueva:
                messagebox.showerror("Error", "Las contraseñas no coinciden")
                return
            sistema.cambiar_password(self.username, nueva)
            messagebox.showinfo("Éxito", "Contraseña actualizada")
        finally:
            sistema.cerrar_conexion()

    def administrar_usuarios(self):
        if not self.es_admin:
            messagebox.showerror("Error", "Solo administradores pueden acceder")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Administrar Usuarios")
        dialog.geometry("700x500")
        dialog.configure(bg='#f0f0f0')
        dialog.transient(self.root)
        dialog.grab_set()

        # La conexión vive mientras el diálogo esté abierto y se cierra al cerrarlo
        sistema_usuarios = SistemaUsuarios()

        def cerrar():
            sistema_usuarios.cerrar_conexion()
            dialog.destroy()

        dialog.protocol("WM_DELETE_WINDOW", cerrar)

        frame = tk.Frame(dialog, bg='white')
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        scrollbar = tk.Scrollbar(frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        tree = ttk.Treeview(frame, columns=("Usuario", "Rol"), show="headings", yscrollcommand=scrollbar.set)
        tree.heading("Usuario", text="Usuario")
        tree.heading("Rol", text="Rol")
        tree.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=tree.yview)

        for usuario in sistema_usuarios.obtener_usuarios():
            tree.insert("", tk.END, iid=usuario[0], values=usuario)

        add_frame = tk.Frame(dialog, bg='white', padx=20, pady=15)
        add_frame.pack(fill=tk.X, pady=10)

        tk.Label(add_frame, text="Nuevo Usuario:", bg='white', font=('Arial', 10)).grid(row=0, column=0, padx=5)
        nuevo_user = tk.Entry(add_frame, width=15, font=('Arial', 10))
        nuevo_user.grid(row=0, column=1, padx=5)

        tk.Label(add_frame, text="Contraseña:", bg='white', font=('Arial', 10)).grid(row=0, column=2, padx=5)
        nueva_pass = tk.Entry(add_frame, width=15, show="*", font=('Arial', 10))
        nueva_pass.grid(row=0, column=3, padx=5)

        tk.Label(add_frame, text="Rol:", bg='white', font=('Arial', 10)).grid(row=0, column=4, padx=5)
        rol_combo = ttk.Combobox(add_frame, values=[ROL_USUARIO, ROL_ADMIN], width=12, state="readonly")
        rol_combo.set(ROL_USUARIO)
        rol_combo.grid(row=0, column=5, padx=5)

        def agregar_usuario():
            username = nuevo_user.get().strip()
            password = nueva_pass.get()
            if not username or not password:
                messagebox.showerror("Error", "Complete usuario y contraseña", parent=dialog)
                return
            error = validar_password_nueva(password)
            if error:
                messagebox.showerror("Error", error, parent=dialog)
                return
            if sistema_usuarios.agregar_usuario(username, password, rol_combo.get()):
                tree.insert("", tk.END, iid=username, values=(username, rol_combo.get()))
                messagebox.showinfo("Éxito", "Usuario agregado", parent=dialog)
                nuevo_user.delete(0, tk.END)
                nueva_pass.delete(0, tk.END)
            else:
                messagebox.showerror("Error", "Usuario ya existe", parent=dialog)

        def eliminar_usuario():
            seleccion = tree.selection()
            if not seleccion:
                return
            usuario = seleccion[0]
            if usuario == "admin":
                messagebox.showerror("Error", "No se puede eliminar el usuario admin", parent=dialog)
            elif usuario == self.username:
                messagebox.showerror("Error", "No puede eliminar su propio usuario", parent=dialog)
            elif messagebox.askyesno("Confirmar", f"¿Eliminar usuario '{usuario}'?", parent=dialog):
                if sistema_usuarios.eliminar_usuario(usuario, self.username):
                    tree.delete(usuario)
                    messagebox.showinfo("Éxito", "Usuario eliminado", parent=dialog)

        button_frame = tk.Frame(dialog, bg='#f0f0f0')
        button_frame.pack(pady=10)

        tk.Button(button_frame, text="Agregar Usuario", command=agregar_usuario,
                  bg='#28a745', fg='white', font=('Arial', 10), padx=15, cursor='hand2').pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Eliminar Usuario", command=eliminar_usuario,
                  bg='#dc3545', fg='white', font=('Arial', 10), padx=15, cursor='hand2').pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Cerrar", command=cerrar,
                  bg='#6c757d', fg='white', font=('Arial', 10), padx=15, cursor='hand2').pack(side=tk.LEFT, padx=5)

    def acerca_de(self):
        messagebox.showinfo("Acerca de",
                            "🏆 SISTEMA DE INVENTARIO v3.1 🏆\n\n"
                            "Desarrollado con:\n"
                            "✓ Python 3.x\n"
                            "✓ Tkinter (Interfaz Gráfica)\n"
                            "✓ SQLite (Base de Datos)\n"
                            "✓ Matplotlib (Gráficos)\n"
                            "✓ ReportLab (Reportes PDF)\n\n"
                            "Características:\n"
                            "✓ Gestión completa de inventario\n"
                            "✓ Gráficos estadísticos en tiempo real\n"
                            "✓ Exportación a CSV/JSON/PDF\n"
                            "✓ Sistema de usuarios con roles\n"
                            "✓ Historial de cambios\n"
                            "✓ Alertas de bajo stock\n"
                            "✓ Interfaz moderna con colores\n\n"
                            f"👤 Usuario: {self.username}\n"
                            f"👔 Rol: {self.rol}\n\n"
                            "© 2026 - Todos los Derechos Reservados\n"
                            "Desarrollado por el Ing. Oscar Mencias XD")

    def on_double_click(self, event):
        if not self.tree.selection():
            return
        if not self.es_admin:                 # el usuario normal solo puede editar la cantidad
            self.editar_cantidad()
            return
        opcion = messagebox.askquestion("Editar", "¿Editar cantidad?\n(No = editar precio)")
        if opcion == 'yes':
            self.editar_cantidad()
        else:
            self.editar_precio()

    def salir(self):
        if messagebox.askokcancel("Salir", "¿Desea salir del programa?"):
            self.inventario.cerrar_conexion()
            self.root.destroy()


def main():
    sesion = {}

    def iniciar_sistema(username, rol):
        sesion["username"] = username
        sesion["rol"] = rol

    # 1) Login: la ventana se cierra por completo antes de abrir la aplicación
    login_root = tk.Tk()
    LoginWindow(login_root, iniciar_sistema)
    login_root.mainloop()

    # 2) Aplicación principal (solo si el login fue exitoso)
    if sesion:
        root = tk.Tk()
        InventarioApp(root, sesion["username"], sesion["rol"])
        root.mainloop()


if __name__ == "__main__":
    main()
