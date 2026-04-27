import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from datetime import datetime
import csv
import json
import os
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import hashlib

class Producto:
    def __init__(self, nombre, cantidad, precio):
        self.nombre = nombre
        self.cantidad = cantidad
        self.precio = str(precio)  # Convertir a string

class Usuario:
    def __init__(self, username, password, rol="usuario"):
        self.username = username
        self.password = hashlib.sha256(password.encode()).hexdigest()
        self.rol = rol

class SistemaUsuarios:
    def __init__(self, db_name="usuarios.db"):
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.crear_tabla()
        self.crear_usuario_admin()
    
    def crear_tabla(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                rol TEXT NOT NULL
            )
        ''')
        self.conn.commit()
    
    def crear_usuario_admin(self):
        self.cursor.execute("SELECT * FROM usuarios WHERE username = 'admin'")
        if not self.cursor.fetchone():
            admin = Usuario("admin", "admin123", "administrador")
            self.cursor.execute("INSERT INTO usuarios (username, password, rol) VALUES (?, ?, ?)",
                              (admin.username, admin.password, admin.rol))
            self.conn.commit()
    
    def verificar_usuario(self, username, password):
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        self.cursor.execute("SELECT * FROM usuarios WHERE username = ? AND password = ?",
                          (username, password_hash))
        return self.cursor.fetchone()
    
    def agregar_usuario(self, username, password, rol="usuario"):
        try:
            usuario = Usuario(username, password, rol)
            self.cursor.execute("INSERT INTO usuarios (username, password, rol) VALUES (?, ?, ?)",
                              (usuario.username, usuario.password, usuario.rol))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def obtener_usuarios(self):
        self.cursor.execute("SELECT username, rol FROM usuarios")
        return self.cursor.fetchall()
    
    def eliminar_usuario(self, username):
        if username != "admin":
            self.cursor.execute("DELETE FROM usuarios WHERE username = ?", (username,))
            self.conn.commit()
            return True
        return False
    
    def cerrar_conexion(self):
        self.conn.close()

class Inventario:
    def __init__(self, db_name="inventario.db"):
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.crear_tabla()
        self.crear_tabla_historial()

    def crear_tabla(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS productos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                cantidad INTEGER NOT NULL,
                precio TEXT NOT NULL,
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        self.conn.commit()

    def crear_tabla_historial(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS historial (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                producto_id INTEGER,
                accion TEXT,
                cantidad_anterior INTEGER,
                cantidad_nueva INTEGER,
                precio_anterior TEXT,
                precio_nuevo TEXT,
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (producto_id) REFERENCES productos (id)
            )
        ''')
        self.conn.commit()

    def agregar_producto(self, producto):
        self.cursor.execute('''
            INSERT INTO productos (nombre, cantidad, precio)
            VALUES (?, ?, ?)
        ''', (producto.nombre, int(producto.cantidad), str(producto.precio)))
        self.conn.commit()
        
        producto_id = self.cursor.lastrowid
        self.registrar_historial(producto_id, "CREACIÓN", cantidad_nueva=producto.cantidad, precio_nuevo=producto.precio)
        return True

    def obtener_productos(self):
        self.cursor.execute("SELECT * FROM productos ORDER BY id")
        return self.cursor.fetchall()

    def eliminar_producto(self, id_producto):
        self.cursor.execute("SELECT * FROM productos WHERE id = ?", (id_producto,))
        producto = self.cursor.fetchone()
        
        if producto:
            self.registrar_historial(id_producto, "ELIMINACIÓN", cantidad_anterior=producto[2], precio_anterior=producto[3])
            self.cursor.execute("DELETE FROM productos WHERE id = ?", (id_producto,))
            self.conn.commit()
            return True, producto[1]
        return False, None

    def buscar_producto(self, nombre):
        self.cursor.execute("SELECT * FROM productos WHERE nombre LIKE ?", (f'%{nombre}%',))
        return self.cursor.fetchall()

    def actualizar_cantidad(self, id_producto, nueva_cantidad):
        self.cursor.execute("SELECT * FROM productos WHERE id = ?", (id_producto,))
        producto = self.cursor.fetchone()
        
        if producto:
            self.registrar_historial(id_producto, "ACTUALIZACIÓN CANTIDAD", 
                                    cantidad_anterior=producto[2], cantidad_nueva=nueva_cantidad)
            self.cursor.execute("UPDATE productos SET cantidad = ? WHERE id = ?", 
                              (int(nueva_cantidad), id_producto))
            self.conn.commit()
            return True, producto[1], producto[2], nueva_cantidad
        return False, None, None, None

    def actualizar_precio(self, id_producto, nuevo_precio):
        self.cursor.execute("SELECT * FROM productos WHERE id = ?", (id_producto,))
        producto = self.cursor.fetchone()
        
        if producto:
            self.registrar_historial(id_producto, "ACTUALIZACIÓN PRECIO",
                                    precio_anterior=producto[3], precio_nuevo=str(nuevo_precio))
            self.cursor.execute("UPDATE productos SET precio = ? WHERE id = ?", 
                              (str(nuevo_precio), id_producto))
            self.conn.commit()
            return True, producto[1], producto[3], nuevo_precio
        return False, None, None, None
    
    def registrar_historial(self, producto_id, accion, cantidad_anterior=None, cantidad_nueva=None, 
                           precio_anterior=None, precio_nuevo=None):
        self.cursor.execute('''
            INSERT INTO historial (producto_id, accion, cantidad_anterior, cantidad_nueva, 
                                  precio_anterior, precio_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (producto_id, accion, cantidad_anterior, cantidad_nueva, 
              str(precio_anterior) if precio_anterior is not None else None, 
              str(precio_nuevo) if precio_nuevo is not None else None))
        self.conn.commit()
    
    def obtener_historial(self, producto_id=None):
        if producto_id:
            self.cursor.execute("SELECT * FROM historial WHERE producto_id = ? ORDER BY fecha DESC", (producto_id,))
        else:
            self.cursor.execute("SELECT * FROM historial ORDER BY fecha DESC LIMIT 100")
        return self.cursor.fetchall()
    
    def obtener_productos_bajo_stock(self, limite=10):
        self.cursor.execute("SELECT * FROM productos WHERE cantidad <= ?", (limite,))
        return self.cursor.fetchall()
    
    def exportar_csv(self, filename):
        productos = self.obtener_productos()
        with open(filename, 'w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(['ID', 'Nombre', 'Cantidad', 'Precio', 'Fecha Registro'])
            for prod in productos:
                writer.writerow(prod)
        return True
    
    def exportar_json(self, filename):
        productos = self.obtener_productos()
        data = []
        for prod in productos:
            data.append({
                'id': prod[0],
                'nombre': prod[1],
                'cantidad': prod[2],
                'precio': prod[3],
                'fecha_registro': prod[4]
            })
        with open(filename, 'w', encoding='utf-8') as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
        return True
    
    def importar_csv(self, filename):
        try:
            with open(filename, 'r', encoding='utf-8') as file:
                reader = csv.DictReader(file)
                for row in reader:
                    producto = Producto(row['Nombre'], int(row['Cantidad']), row['Precio'])
                    self.agregar_producto(producto)
            return True
        except Exception as e:
            print(f"Error al importar: {e}")
            return False
    
    def generar_reporte_pdf(self, filename):
        doc = SimpleDocTemplate(filename, pagesize=letter)
        story = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], 
                                    fontSize=24, textColor=colors.HexColor('#1a3a6b'))
        
        title = Paragraph("Reporte de Inventario", title_style)
        story.append(title)
        story.append(Spacer(1, 0.3*inch))
        
        fecha = Paragraph(f"Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal'])
        story.append(fecha)
        story.append(Spacer(1, 0.3*inch))
        
        productos = self.obtener_productos()
        data = [['ID', 'Producto', 'Cantidad', 'Precio']]
        for prod in productos:
            data.append([str(prod[0]), prod[1], str(prod[2]), f"${prod[3]}"])
        
        table = Table(data)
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
        story.append(Spacer(1, 0.3*inch))
        
        total_productos = len(productos)
        # Convertir precio a float para cálculos
        total_valor = sum(prod[2] * float(prod[3]) for prod in productos)
        stats_text = f"Total de productos: {total_productos} | Valor total: ${total_valor:.2f}"
        story.append(Paragraph(stats_text, styles['Normal']))
        
        doc.build(story)
        return True
    
    def cerrar_conexion(self):
        self.conn.close()

class LoginWindow:
    def __init__(self, root, on_success):
        self.root = root
        self.on_success = on_success
        self.sistema_usuarios = SistemaUsuarios()
        
        self.root.title("Login - Sistema de Inventario")
        self.root.geometry("500x450")
        self.root.resizable(False, False)
        
        self.root.configure(bg='#1a3a6b')
        self.center_window()
        self.setup_ui()
    
    def center_window(self):
        self.root.update_idletasks()
        width = 500
        height = 450
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
    
    def setup_ui(self):
        main_frame = tk.Frame(self.root, bg='#1a3a6b')
        main_frame.pack(expand=True, fill=tk.BOTH, padx=30, pady=30)
        
        title = tk.Label(main_frame, text="SISTEMA DE INVENTARIO", 
                        font=('Arial', 22, 'bold'), bg='#1a3a6b', fg='white')
        title.pack(pady=(0, 10))
        
        subtitle = tk.Label(main_frame, text="Iniciar Sesión", 
                           font=('Arial', 14), bg='#1a3a6b', fg='#ffd700')
        subtitle.pack(pady=(0, 30))
        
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
        
        login_btn = tk.Button(button_frame, text="INICIAR SESIÓN", 
                             command=self.login,
                             bg='#ffd700', fg='#1a3a6b', 
                             font=('Arial', 12, 'bold'),
                             padx=30, pady=8, 
                             relief=tk.RAISED, bd=2,
                             cursor='hand2')
        login_btn.pack(side=tk.LEFT, padx=5)
        
        clear_btn = tk.Button(button_frame, text="LIMPIAR", 
                             command=self.clear_fields,
                             bg='#6c757d', fg='white', 
                             font=('Arial', 12, 'bold'),
                             padx=30, pady=8, 
                             relief=tk.RAISED, bd=2,
                             cursor='hand2')
        clear_btn.pack(side=tk.LEFT, padx=5)
        
        info_frame = tk.Frame(inner_frame, bg='white', relief=tk.SUNKEN, bd=1)
        info_frame.pack(fill=tk.X, pady=15)
        
        info_text = tk.Label(info_frame, 
                            text="💡 Credenciales por defecto:\nUsuario: admin | Contraseña: admin123",
                            font=('Arial', 9), bg='#f8f9fa', fg='#666',
                            justify=tk.CENTER, padx=15, pady=10)
        info_text.pack()
        
        self.username_entry.bind('<Return>', lambda event: self.login())
        self.password_entry.bind('<Return>', lambda event: self.login())
        self.username_entry.focus()
    
    def clear_fields(self):
        self.username_entry.delete(0, tk.END)
        self.password_entry.delete(0, tk.END)
        self.username_entry.focus()
    
    def login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        
        if not username or not password:
            messagebox.showerror("Error", "Por favor ingrese usuario y contraseña")
            return
        
        usuario = self.sistema_usuarios.verificar_usuario(username, password)
        if usuario:
            self.sistema_usuarios.cerrar_conexion()
            self.on_success(usuario[1], usuario[3])
            self.root.destroy()
        else:
            messagebox.showerror("Error", "Usuario o contraseña incorrectos")
            self.password_entry.delete(0, tk.END)
            self.password_entry.focus()

class InventarioApp:
    def __init__(self, root, username, rol):
        self.root = root
        self.username = username
        self.rol = rol
        self.root.title(f"Sistema de Inventario - Usuario: {username} ({rol})")
        self.root.geometry("1400x800")
        self.root.configure(bg='#f0f0f0')
        
        self.center_window()
        self.setup_styles()
        self.inventario = Inventario()
        self.setup_ui()
        self.actualizar_tabla()
        self.actualizar_grafico()
    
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
    
    def setup_ui(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Archivo", menu=file_menu)
        file_menu.add_command(label="Exportar a CSV", command=self.exportar_csv)
        file_menu.add_command(label="Exportar a JSON", command=self.exportar_json)
        file_menu.add_command(label="Importar CSV", command=self.importar_csv)
        file_menu.add_command(label="Generar Reporte PDF", command=self.generar_reporte_pdf)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self.salir)
        
        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Herramientas", menu=tools_menu)
        tools_menu.add_command(label="Productos con Bajo Stock", command=self.mostrar_bajo_stock)
        tools_menu.add_command(label="Ver Historial", command=self.mostrar_historial)
        if self.rol == "administrador":
            tools_menu.add_separator()
            tools_menu.add_command(label="Administrar Usuarios", command=self.administrar_usuarios)
        
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Ayuda", menu=help_menu)
        help_menu.add_command(label="Acerca de", command=self.acerca_de)
        
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        title_frame = tk.Frame(main_frame, bg='#1a3a6b', height=70)
        title_frame.pack(fill=tk.X, pady=(0,10))
        title_frame.pack_propagate(False)
        
        title_label = tk.Label(title_frame, text="SISTEMA DE INVENTARIO", 
                              font=('Arial', 22, 'bold'), bg='#1a3a6b', fg='white')
        title_label.pack(expand=True)
        
        button_frame = tk.Frame(main_frame, bg='#f0f0f0')
        button_frame.pack(fill=tk.X, pady=10)
        
        buttons = [
            ("➕ Agregar Producto", self.agregar_producto, '#28a745'),
            ("📊 Editar Cantidad", self.editar_cantidad, '#17a2b8'),
            ("💰 Editar Precio", self.editar_precio, '#17a2b8'),
            ("❌ Eliminar Producto", self.eliminar_producto, '#dc3545'),
            ("🔍 Buscar", self.buscar_producto, '#ffc107'),
            ("🔄 Actualizar", self.actualizar_tabla, '#007bff'),
            ("📈 Ver Gráfico", self.mostrar_grafico, '#6f42c1')
        ]
        
        for text, command, color in buttons:
            btn = tk.Button(button_frame, text=text, command=command,
                          bg=color, fg='white', font=('Arial', 10, 'bold'),
                          padx=15, pady=5, relief=tk.RAISED, bd=2,
                          cursor='hand2')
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
        table_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0,5))
        
        scrollbar_y = tk.Scrollbar(table_frame)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        
        scrollbar_x = tk.Scrollbar(table_frame, orient=tk.HORIZONTAL)
        scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        
        self.tree = ttk.Treeview(table_frame, columns=("ID", "Producto", "Cantidad", "Precio"), 
                                 show="headings", yscrollcommand=scrollbar_y.set,
                                 xscrollcommand=scrollbar_x.set, height=20)
        
        self.tree.heading("ID", text="ID")
        self.tree.heading("Producto", text="Producto")
        self.tree.heading("Cantidad", text="Cantidad")
        self.tree.heading("Precio", text="Precio")
        
        self.tree.column("ID", width=60, anchor=tk.CENTER)
        self.tree.column("Producto", width=350)
        self.tree.column("Cantidad", width=100, anchor=tk.CENTER)
        self.tree.column("Precio", width=120, anchor=tk.CENTER)
        
        self.tree.pack(fill=tk.BOTH, expand=True)
        
        scrollbar_y.config(command=self.tree.yview)
        scrollbar_x.config(command=self.tree.xview)
        
        self.graph_frame = tk.Frame(content_frame, bg='white', relief=tk.RAISED, bd=1)
        self.graph_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))
        
        stats_frame = tk.Frame(main_frame, bg='#1a3a6b', height=50)
        stats_frame.pack(fill=tk.X, pady=(10,0))
        stats_frame.pack_propagate(False)
        
        self.stats_label = tk.Label(stats_frame, text="", font=('Arial', 12, 'bold'),
                                   bg='#1a3a6b', fg='white')
        self.stats_label.pack(expand=True)
        
        self.tree.bind('<Double-Button-1>', self.on_double_click)
        
        self.figura = None
        self.canvas = None
    
    def actualizar_tabla(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        productos = self.inventario.obtener_productos()
        
        for prod in productos:
            self.tree.insert("", tk.END, values=(prod[0], prod[1], prod[2], f"${prod[3]}"))
        
        total_productos = len(productos)
        total_valor = sum(prod[2] * float(prod[3]) for prod in productos)
        self.stats_label.config(text=f"📦 Total de productos: {total_productos} | 💰 Valor total: ${total_valor:,.2f}")
        
        self.actualizar_grafico()
    
    def actualizar_grafico(self):
        if hasattr(self, 'canvas') and self.canvas:
            self.canvas.get_tk_widget().destroy()
        
        productos = self.inventario.obtener_productos()
        if productos:
            nombres = [prod[1][:15] for prod in productos[:10]]
            cantidades = [prod[2] for prod in productos[:10]]
            
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8, 4))
            fig.patch.set_facecolor('#1a3a6b')
            
            colors_bar = plt.cm.Blues(range(50, 250, 20))
            ax1.bar(nombres, cantidades, color=colors_bar, edgecolor='#1a3a6b', linewidth=2)
            ax1.set_title('Top 10 Productos por Cantidad', color='white', fontsize=10, fontweight='bold')
            ax1.set_xlabel('Productos', color='white', fontsize=8)
            ax1.set_ylabel('Cantidad', color='white', fontsize=8)
            ax1.tick_params(colors='white', labelsize=8)
            ax1.set_xticklabels(nombres, rotation=45, ha='right')
            
            valores = [prod[2] * float(prod[3]) for prod in productos[:5]]
            colores_pie = ['#ffd700', '#ffed4a', '#fff5b8', '#ffeaa7', '#fdcb6e']
            ax2.pie(valores, labels=nombres[:5], autopct='%1.1f%%', colors=colores_pie,
                   textprops={'color': '#1a3a6b', 'fontsize': 8, 'fontweight': 'bold'})
            ax2.set_title('Distribución de Valor (Top 5)', color='white', fontsize=10, fontweight='bold')
            
            plt.tight_layout()
            
            self.canvas = FigureCanvasTkAgg(fig, self.graph_frame)
            self.canvas.draw()
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
    
    def mostrar_grafico(self):
        self.actualizar_grafico()
        messagebox.showinfo("Información", "Gráfico actualizado en el panel derecho")
    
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
        
        title = tk.Label(dialog, text="Agregar Nuevo Producto", font=('Arial', 16, 'bold'),
                        bg='#1a3a6b', fg='white')
        title.pack(fill=tk.X, pady=10)
        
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
        
        def guardar():
            nombre = nombre_entry.get().strip()
            cantidad = cantidad_entry.get().strip()
            precio = precio_entry.get().strip()
            
            if not nombre or not cantidad or not precio:
                messagebox.showerror("Error", "Todos los campos son obligatorios")
                return
            
            try:
                cantidad = int(cantidad)
                # El precio se guarda como string, solo validamos que sea un número válido
                float(precio)  # Validar que sea un número
                
                if cantidad < 0 or float(precio) < 0:
                    messagebox.showerror("Error", "Cantidad y precio deben ser positivos")
                    return
                
                producto = Producto(nombre, cantidad, precio)
                self.inventario.agregar_producto(producto)
                self.actualizar_tabla()
                messagebox.showinfo("Éxito", f"Producto '{nombre}' agregado exitosamente")
                dialog.destroy()
                
            except ValueError:
                messagebox.showerror("Error", "Cantidad debe ser un número entero y precio un número decimal")
        
        button_frame = tk.Frame(dialog, bg='#f0f0f0')
        button_frame.pack(pady=20)
        
        tk.Button(button_frame, text="Guardar", command=guardar,
                 bg='#28a745', fg='white', font=('Arial', 11, 'bold'),
                 padx=20, pady=5, cursor='hand2').pack(side=tk.LEFT, padx=10)
        tk.Button(button_frame, text="Cancelar", command=dialog.destroy,
                 bg='#dc3545', fg='white', font=('Arial', 11, 'bold'),
                 padx=20, pady=5, cursor='hand2').pack(side=tk.LEFT, padx=10)
    
    def eliminar_producto(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Advertencia", "Seleccione un producto para eliminar")
            return
        
        item = self.tree.item(seleccion[0])
        id_producto = item['values'][0]
        nombre_producto = item['values'][1]
        
        if messagebox.askyesno("Confirmar", f"¿Eliminar '{nombre_producto}'?"):
            exito, nombre = self.inventario.eliminar_producto(id_producto)
            if exito:
                self.actualizar_tabla()
                messagebox.showinfo("Éxito", f"Producto '{nombre}' eliminado")
    
    def editar_cantidad(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Advertencia", "Seleccione un producto")
            return
        
        item = self.tree.item(seleccion[0])
        id_producto = item['values'][0]
        nombre_producto = item['values'][1]
        cantidad_actual = item['values'][2]
        
        nueva_cantidad = simpledialog.askinteger("Editar Cantidad", 
                                                f"Producto: {nombre_producto}\nCantidad actual: {cantidad_actual}\n\nNueva cantidad:",
                                                minvalue=0, parent=self.root)
        
        if nueva_cantidad is not None:
            exito, nombre, _, nueva = self.inventario.actualizar_cantidad(id_producto, nueva_cantidad)
            if exito:
                self.actualizar_tabla()
                messagebox.showinfo("Éxito", f"Cantidad actualizada a {nueva}")
    
    def editar_precio(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Advertencia", "Seleccione un producto")
            return
        
        item = self.tree.item(seleccion[0])
        id_producto = item['values'][0]
        nombre_producto = item['values'][1]
        precio_actual = float(item['values'][3].replace('$', ''))
        
        nuevo_precio = simpledialog.askfloat("Editar Precio", 
                                            f"Producto: {nombre_producto}\nPrecio actual: ${precio_actual:.2f}\n\nNuevo precio:",
                                            minvalue=0, parent=self.root)
        
        if nuevo_precio is not None:
            exito, nombre, _, nueva = self.inventario.actualizar_precio(id_producto, nuevo_precio)
            if exito:
                self.actualizar_tabla()
                messagebox.showinfo("Éxito", f"Precio actualizado a ${nueva:.2f}")
    
    def buscar_producto(self):
        busqueda = self.search_entry.get().strip()
        
        if not busqueda:
            self.actualizar_tabla()
            return
        
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        productos = self.inventario.buscar_producto(busqueda)
        
        if productos:
            for prod in productos:
                self.tree.insert("", tk.END, values=(prod[0], prod[1], prod[2], f"${prod[3]}"))
            self.stats_label.config(text=f"Resultados: {len(productos)} productos encontrados")
        else:
            messagebox.showinfo("Información", f"No se encontraron productos con '{busqueda}'")
            self.actualizar_tabla()
    
    def exportar_csv(self):
        filename = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if filename:
            if self.inventario.exportar_csv(filename):
                messagebox.showinfo("Éxito", f"Inventario exportado a {filename}")
    
    def exportar_json(self):
        filename = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON files", "*.json")])
        if filename:
            if self.inventario.exportar_json(filename):
                messagebox.showinfo("Éxito", f"Inventario exportado a {filename}")
    
    def importar_csv(self):
        filename = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if filename:
            if self.inventario.importar_csv(filename):
                self.actualizar_tabla()
                messagebox.showinfo("Éxito", "Importación completada")
    
    def generar_reporte_pdf(self):
        filename = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")])
        if filename:
            if self.inventario.generar_reporte_pdf(filename):
                messagebox.showinfo("Éxito", f"Reporte PDF generado: {filename}")
    
    def mostrar_bajo_stock(self):
        productos = self.inventario.obtener_productos_bajo_stock()
        if productos:
            mensaje = "⚠️ Productos con bajo stock (≤10 unidades):\n\n"
            for prod in productos:
                mensaje += f"• {prod[1]}: {prod[2]} unidades\n"
            messagebox.showwarning("Alerta de Stock", mensaje)
        else:
            messagebox.showinfo("Información", "No hay productos con bajo stock")
    
    def mostrar_historial(self):
        historial = self.inventario.obtener_historial()
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Historial de Cambios")
        dialog.geometry("900x500")
        dialog.configure(bg='#f0f0f0')
        
        frame = tk.Frame(dialog, bg='white')
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = tk.Scrollbar(frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        tree = ttk.Treeview(frame, columns=("ID Producto", "Acción", "Cantidad Ant", "Cantidad Nueva", "Precio Ant", "Precio Nuevo", "Fecha"),
                           show="headings", yscrollcommand=scrollbar.set)
        
        tree.heading("ID Producto", text="ID Producto")
        tree.heading("Acción", text="Acción")
        tree.heading("Cantidad Ant", text="Cantidad Ant.")
        tree.heading("Cantidad Nueva", text="Cantidad Nueva")
        tree.heading("Precio Ant", text="Precio Ant.")
        tree.heading("Precio Nuevo", text="Precio Nuevo")
        tree.heading("Fecha", text="Fecha")
        
        tree.column("ID Producto", width=80)
        tree.column("Acción", width=150)
        tree.column("Cantidad Ant", width=100)
        tree.column("Cantidad Nueva", width=100)
        tree.column("Precio Ant", width=100)
        tree.column("Precio Nuevo", width=100)
        tree.column("Fecha", width=180)
        
        tree.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=tree.yview)
        
        for item in historial:
            tree.insert("", tk.END, values=item)
    
    def administrar_usuarios(self):
        if self.rol != "administrador":
            messagebox.showerror("Error", "Solo administradores pueden acceder")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Administrar Usuarios")
        dialog.geometry("600x500")
        dialog.configure(bg='#f0f0f0')
        
        frame = tk.Frame(dialog, bg='white')
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = tk.Scrollbar(frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        tree = ttk.Treeview(frame, columns=("Usuario", "Rol"), show="headings", yscrollcommand=scrollbar.set)
        tree.heading("Usuario", text="Usuario")
        tree.heading("Rol", text="Rol")
        tree.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=tree.yview)
        
        sistema_usuarios = SistemaUsuarios()
        for usuario in sistema_usuarios.obtener_usuarios():
            tree.insert("", tk.END, values=usuario)
        
        add_frame = tk.Frame(dialog, bg='white', padx=20, pady=15)
        add_frame.pack(fill=tk.X, pady=10)
        
        tk.Label(add_frame, text="Nuevo Usuario:", bg='white', font=('Arial', 10)).grid(row=0, column=0, padx=5)
        nuevo_user = tk.Entry(add_frame, width=15, font=('Arial', 10))
        nuevo_user.grid(row=0, column=1, padx=5)
        
        tk.Label(add_frame, text="Contraseña:", bg='white', font=('Arial', 10)).grid(row=0, column=2, padx=5)
        nueva_pass = tk.Entry(add_frame, width=15, show="*", font=('Arial', 10))
        nueva_pass.grid(row=0, column=3, padx=5)
        
        tk.Label(add_frame, text="Rol:", bg='white', font=('Arial', 10)).grid(row=0, column=4, padx=5)
        rol_combo = ttk.Combobox(add_frame, values=["usuario", "administrador"], width=12)
        rol_combo.set("usuario")
        rol_combo.grid(row=0, column=5, padx=5)
        
        def agregar_usuario():
            if nuevo_user.get() and nueva_pass.get():
                if sistema_usuarios.agregar_usuario(nuevo_user.get(), nueva_pass.get(), rol_combo.get()):
                    tree.insert("", tk.END, values=(nuevo_user.get(), rol_combo.get()))
                    messagebox.showinfo("Éxito", "Usuario agregado")
                    nuevo_user.delete(0, tk.END)
                    nueva_pass.delete(0, tk.END)
                else:
                    messagebox.showerror("Error", "Usuario ya existe")
        
        def eliminar_usuario():
            seleccion = tree.selection()
            if seleccion:
                item = tree.item(seleccion[0])
                usuario = item['values'][0]
                if usuario != "admin":
                    if messagebox.askyesno("Confirmar", f"¿Eliminar usuario '{usuario}'?"):
                        if sistema_usuarios.eliminar_usuario(usuario):
                            tree.delete(seleccion[0])
                            messagebox.showinfo("Éxito", "Usuario eliminado")
                else:
                    messagebox.showerror("Error", "No se puede eliminar el usuario admin")
        
        button_frame = tk.Frame(dialog, bg='#f0f0f0')
        button_frame.pack(pady=10)
        
        tk.Button(button_frame, text="Agregar Usuario", command=agregar_usuario,
                 bg='#28a745', fg='white', font=('Arial', 10), padx=15, cursor='hand2').pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Eliminar Usuario", command=eliminar_usuario,
                 bg='#dc3545', fg='white', font=('Arial', 10), padx=15, cursor='hand2').pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Cerrar", command=dialog.destroy,
                 bg='#6c757d', fg='white', font=('Arial', 10), padx=15, cursor='hand2').pack(side=tk.LEFT, padx=5)
        
        sistema_usuarios.cerrar_conexion()
    
    def acerca_de(self):
        messagebox.showinfo("Acerca de", 
                           "🏆 SISTEMA DE INVENTARIO v2.0 🏆\n\n"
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
                           "© 2026 - Todos los Derechos Reservados"
                           "Desarrollado por el Ing. Oscar Mencias XD")
    
    def on_double_click(self, event):
        seleccion = self.tree.selection()
        if seleccion:
            opcion = messagebox.askquestion("Editar", "¿Editar cantidad?\n(No = editar precio)")
            if opcion == 'yes':
                self.editar_cantidad()
            else:
                self.editar_precio()
    
    def salir(self):
        if messagebox.askokcancel("Salir", "¿Desea salir del programa?"):
            self.inventario.cerrar_conexion()
            self.root.quit()
            self.root.destroy()

def main():
    login_root = tk.Tk()
    
    def iniciar_sistema(username, rol):
        root = tk.Tk()
        app = InventarioApp(root, username, rol)
        root.mainloop()
    
    app = LoginWindow(login_root, iniciar_sistema)
    login_root.mainloop()

if __name__ == "__main__":
    main()