import tkinter as tk
from tkinter import ttk, messagebox
import json
from datetime import datetime

class CreditScoreSimulator:
    def __init__(self, root):
        self.root = root
        self.root.title("Simulador de Evaluación de Crédito - CreditScore Pro")
        self.root.geometry("800x600")
        self.root.configure(bg='#f0f0f0')
        
        # Variables para almacenar datos
        self.historial_crediticio = tk.StringVar()
        self.ingresos_mensuales = tk.DoubleVar()
        self.deudas_mensuales = tk.DoubleVar()
        self.monto_prestamo = tk.DoubleVar()
        self.plazo_meses = tk.IntVar()
        self.edad = tk.IntVar()
        self.empleo_anos = tk.DoubleVar()
        
        # Configurar el estilo
        self.setup_styles()
        
        # Crear la interfaz
        self.create_widgets()
        
        # Historial de evaluaciones
        self.historial_evaluaciones = []
        
    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TLabel', background='#f0f0f0', font=('Arial', 10))
        style.configure('TButton', font=('Arial', 10, 'bold'))
        style.configure('Title.TLabel', font=('Arial', 16, 'bold'))
        
    def create_widgets(self):
        # Frame principal
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Título
        title_label = ttk.Label(main_frame, text="SIMULADOR DE EVALUACIÓN DE CRÉDITO", 
                                style='Title.TLabel')
        title_label.grid(row=0, column=0, columnspan=2, pady=20)
        
        # Sección de datos del solicitante
        info_frame = ttk.LabelFrame(main_frame, text="Información del Solicitante", padding="10")
        info_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=10)
        
        # Historial crediticio
        ttk.Label(info_frame, text="Historial Crediticio:").grid(row=0, column=0, sticky=tk.W, pady=5)
        historial_combo = ttk.Combobox(info_frame, textvariable=self.historial_crediticio, 
                                       values=["Excelente", "Bueno", "Regular", "Malo", "Sin historial"])
        historial_combo.grid(row=0, column=1, sticky=(tk.W, tk.E), pady=5)
        historial_combo.current(1)
        
        # Edad
        ttk.Label(info_frame, text="Edad:").grid(row=1, column=0, sticky=tk.W, pady=5)
        ttk.Entry(info_frame, textvariable=self.edad, width=20).grid(row=1, column=1, sticky=tk.W, pady=5)
        
        # Años en empleo actual
        ttk.Label(info_frame, text="Años en empleo actual:").grid(row=2, column=0, sticky=tk.W, pady=5)
        ttk.Entry(info_frame, textvariable=self.empleo_anos, width=20).grid(row=2, column=1, sticky=tk.W, pady=5)
        
        # Ingresos mensuales
        ttk.Label(info_frame, text="Ingresos Mensuales ($):").grid(row=3, column=0, sticky=tk.W, pady=5)
        ttk.Entry(info_frame, textvariable=self.ingresos_mensuales, width=20).grid(row=3, column=1, sticky=tk.W, pady=5)
        
        # Deudas mensuales
        ttk.Label(info_frame, text="Deudas Mensuales ($):").grid(row=4, column=0, sticky=tk.W, pady=5)
        ttk.Entry(info_frame, textvariable=self.deudas_mensuales, width=20).grid(row=4, column=1, sticky=tk.W, pady=5)
        
        # Sección del préstamo
        loan_frame = ttk.LabelFrame(main_frame, text="Información del Préstamo", padding="10")
        loan_frame.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=10)
        
        # Monto del préstamo
        ttk.Label(loan_frame, text="Monto del Préstamo ($):").grid(row=0, column=0, sticky=tk.W, pady=5)
        ttk.Entry(loan_frame, textvariable=self.monto_prestamo, width=20).grid(row=0, column=1, sticky=tk.W, pady=5)
        
        # Plazo en meses
        ttk.Label(loan_frame, text="Plazo (meses):").grid(row=1, column=0, sticky=tk.W, pady=5)
        ttk.Entry(loan_frame, textvariable=self.plazo_meses, width=20).grid(row=1, column=1, sticky=tk.W, pady=5)
        
        # Botón de evaluación
        evaluar_btn = ttk.Button(main_frame, text="EVALUAR CRÉDITO", command=self.evaluar_credito)
        evaluar_btn.grid(row=3, column=0, columnspan=2, pady=20)
        
        # Área de resultados
        results_frame = ttk.LabelFrame(main_frame, text="Resultados de la Evaluación", padding="10")
        results_frame.grid(row=4, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)
        
        # Text widget para resultados
        self.resultados_text = tk.Text(results_frame, height=10, width=70, wrap=tk.WORD)
        self.resultados_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Scrollbar para resultados
        scrollbar = ttk.Scrollbar(results_frame, orient="vertical", command=self.resultados_text.yview)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.resultados_text.configure(yscrollcommand=scrollbar.set)
        
        # Frame para acciones adicionales
        actions_frame = ttk.Frame(main_frame)
        actions_frame.grid(row=5, column=0, columnspan=2, pady=10)
        
        ttk.Button(actions_frame, text="Limpiar Campos", command=self.limpiar_campos).pack(side=tk.LEFT, padx=5)
        ttk.Button(actions_frame, text="Ver Historial", command=self.mostrar_historial).pack(side=tk.LEFT, padx=5)
        ttk.Button(actions_frame, text="Guardar Evaluación", command=self.guardar_evaluacion).pack(side=tk.LEFT, padx=5)
        
    def calcular_puntaje_credito(self):
        """Calcula el puntaje de crédito basado en múltiples factores"""
        puntaje = 0
        
        # Factor 1: Historial crediticio (0-30 puntos)
        historial_map = {
            "Excelente": 30,
            "Bueno": 25,
            "Regular": 15,
            "Malo": 5,
            "Sin historial": 10
        }
        historial = self.historial_crediticio.get()
        puntaje += historial_map.get(historial, 10)
        
        # Factor 2: Capacidad de pago (0-25 puntos)
        if self.ingresos_mensuales.get() > 0:
            capacidad_pago = (self.ingresos_mensuales.get() - self.deudas_mensuales.get()) / self.ingresos_mensuales.get()
            if capacidad_pago >= 0.5:
                puntaje += 25
            elif capacidad_pago >= 0.3:
                puntaje += 20
            elif capacidad_pago >= 0.2:
                puntaje += 15
            elif capacidad_pago >= 0.1:
                puntaje += 10
            else:
                puntaje += 5
        else:
            puntaje += 0
            
        # Factor 3: Relación deuda-ingreso (0-15 puntos)
        if self.ingresos_mensuales.get() > 0:
            relacion_deuda = self.deudas_mensuales.get() / self.ingresos_mensuales.get()
            if relacion_deuda <= 0.2:
                puntaje += 15
            elif relacion_deuda <= 0.3:
                puntaje += 12
            elif relacion_deuda <= 0.4:
                puntaje += 8
            elif relacion_deuda <= 0.5:
                puntaje += 5
            else:
                puntaje += 0
        else:
            puntaje += 0
            
        # Factor 4: Estabilidad laboral (0-15 puntos)
        anos_empleo = self.empleo_anos.get()
        if anos_empleo >= 5:
            puntaje += 15
        elif anos_empleo >= 3:
            puntaje += 12
        elif anos_empleo >= 1:
            puntaje += 8
        elif anos_empleo >= 0.5:
            puntaje += 5
        else:
            puntaje += 2
            
        # Factor 5: Edad (0-15 puntos)
        edad = self.edad.get()
        if 25 <= edad <= 45:
            puntaje += 15
        elif 46 <= edad <= 60:
            puntaje += 12
        elif 18 <= edad <= 24:
            puntaje += 8
        elif edad > 60:
            puntaje += 10
        else:
            puntaje += 0
            
        return puntaje
        
    def calcular_monto_maximo(self):
        """Calcula el monto máximo recomendado basado en ingresos"""
        ingresos_mensuales = self.ingresos_mensuales.get()
        deudas_mensuales = self.deudas_mensuales.get()
        capacidad_pago_mensual = (ingresos_mensuales - deudas_mensuales) * 0.35
        plazo_meses = self.plazo_meses.get()
        
        if plazo_meses > 0 and capacidad_pago_mensual > 0:
            return capacidad_pago_mensual * plazo_meses
        return 0
        
    def evaluar_credito(self):
        """Realiza la evaluación completa del crédito"""
        # Validar campos obligatorios
        if not self.validar_campos():
            return
            
        # Calcular puntaje
        puntaje = self.calcular_puntaje_credito()
        monto_maximo = self.calcular_monto_maximo()
        monto_solicitado = self.monto_prestamo.get()
        
        # Determinar aprobación
        if puntaje >= 70:
            nivel_riesgo = "Bajo"
            aprobacion = "APROBADO"
            color = "green"
        elif puntaje >= 50:
            nivel_riesgo = "Medio"
            aprobacion = "APROBADO CONDICIONAL"
            color = "orange"
        elif puntaje >= 30:
            nivel_riesgo = "Alto"
            aprobacion = "RECHAZADO"
            color = "red"
        else:
            nivel_riesgo = "Muy Alto"
            aprobacion = "RECHAZADO"
            color = "red"
            
        # Verificar si supera el monto máximo
        if aprobacion in ["APROBADO", "APROBADO CONDICIONAL"] and monto_solicitado > monto_maximo:
            aprobacion = "RECHAZADO"
            nivel_riesgo = "Alto"
            color = "red"
            motivo_rechazo = f"\n❌ Monto solicitado excede el máximo recomendado (${monto_maximo:,.2f})"
        else:
            motivo_rechazo = ""
            
        # Crear mensaje de resultado
        resultado = f"""
{'='*60}
RESULTADO DE LA EVALUACIÓN
{'='*60}

📊 PUNTAJE DE CRÉDITO: {puntaje}/100
🎯 NIVEL DE RIESGO: {nivel_riesgo}
✅ DECISIÓN: {aprobacion}

📈 DETALLES DEL ANÁLISIS:
• Historial Crediticio: {self.historial_crediticio.get()}
• Capacidad de Pago: {"Buena" if (self.ingresos_mensuales.get() - self.deudas_mensuales.get()) > self.ingresos_mensuales.get() * 0.3 else "Limitada"}
• Relación Deuda/Ingreso: {(self.deudas_mensuales.get()/self.ingresos_mensuales.get()*100):.1f}% (Máximo recomendado: 40%)
• Estabilidad Laboral: {self.empleo_anos.get():.1f} años
• Monto Solicitado: ${monto_solicitado:,.2f}
• Monto Máximo Recomendado: ${monto_maximo:,.2f}
• Capacidad de Pago Mensual: ${(self.ingresos_mensuales.get() - self.deudas_mensuales.get()):,.2f}

💡 RECOMENDACIÓN:
"""
        
        if aprobacion == "APROBADO":
            resultado += "✓ Crédito aprobado. Se recomienda tasa preferencial.\n"
            resultado += f"✓ Pago mensual estimado: ${self.calcular_pago_mensual():,.2f}"
        elif aprobacion == "APROBADO CONDICIONAL":
            resultado += "⚠ Crédito aprobado condicionalmente. Considerar:\n"
            resultado += "  - Tasa de interés más alta\n"
            resultado += "  - Reducir el monto solicitado\n"
            resultado += "  - Mejorar historial crediticio"
        else:
            resultado += "❌ Crédito no aprobado. Para mejorar:\n"
            resultado += "  - Mejorar historial crediticio\n"
            resultado += "  - Reducir deudas existentes\n"
            resultado += "  - Aumentar ingresos\n"
            resultado += f"  - Solicitar un monto menor (máximo: ${monto_maximo:,.2f})"
            
        resultado += motivo_rechazo
        resultado += f"\n{'='*60}"
        
        # Mostrar resultado con color
        self.resultados_text.delete(1.0, tk.END)
        self.resultados_text.insert(1.0, resultado)
        
        # Cambiar color según aprobación
        if aprobacion == "APROBADO":
            self.resultados_text.tag_add("aprobado", "1.0", tk.END)
            self.resultados_text.tag_config("aprobado", foreground="green")
        elif aprobacion == "APROBADO CONDICIONAL":
            self.resultados_text.tag_add("condicional", "1.0", tk.END)
            self.resultados_text.tag_config("condicional", foreground="orange")
        else:
            self.resultados_text.tag_add("rechazado", "1.0", tk.END)
            self.resultados_text.tag_config("rechazado", foreground="red")
            
        # Guardar en historial
        self.guardar_en_historial(puntaje, aprobacion, monto_solicitado)
        
    def calcular_pago_mensual(self):
        """Calcula el pago mensual estimado (tasa fija del 12% anual)"""
        monto = self.monto_prestamo.get()
        meses = self.plazo_meses.get()
        if meses > 0 and monto > 0:
            tasa_mensual = 0.12 / 12  # 12% anual
            pago = monto * (tasa_mensual * (1 + tasa_mensual)**meses) / ((1 + tasa_mensual)**meses - 1)
            return pago
        return 0
        
    def validar_campos(self):
        """Valida que todos los campos requeridos estén llenos y sean válidos"""
        try:
            if self.ingresos_mensuales.get() <= 0:
                messagebox.showerror("Error", "Los ingresos mensuales deben ser mayores a 0")
                return False
            if self.edad.get() < 18:
                messagebox.showerror("Error", "El solicitante debe ser mayor de 18 años")
                return False
            if self.monto_prestamo.get() <= 0:
                messagebox.showerror("Error", "El monto del préstamo debe ser mayor a 0")
                return False
            if self.plazo_meses.get() <= 0:
                messagebox.showerror("Error", "El plazo debe ser mayor a 0 meses")
                return False
            if not self.historial_crediticio.get():
                messagebox.showerror("Error", "Seleccione un historial crediticio")
                return False
            return True
        except tk.TclError:
            messagebox.showerror("Error", "Por favor complete todos los campos numéricos correctamente")
            return False
            
    def limpiar_campos(self):
        """Limpia todos los campos del formulario"""
        self.historial_crediticio.set("Bueno")
        self.ingresos_mensuales.set(0)
        self.deudas_mensuales.set(0)
        self.monto_prestamo.set(0)
        self.plazo_meses.set(0)
        self.edad.set(0)
        self.empleo_anos.set(0)
        self.resultados_text.delete(1.0, tk.END)
        
    def guardar_en_historial(self, puntaje, decision, monto):
        """Guarda la evaluación en el historial"""
        evaluacion = {
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "puntaje": puntaje,
            "decision": decision,
            "monto": monto,
            "ingresos": self.ingresos_mensuales.get(),
            "deudas": self.deudas_mensuales.get()
        }
        self.historial_evaluaciones.append(evaluacion)
        
    def mostrar_historial(self):
        """Muestra el historial de evaluaciones"""
        if not self.historial_evaluaciones:
            messagebox.showinfo("Historial", "No hay evaluaciones guardadas aún")
            return
            
        historial_win = tk.Toplevel(self.root)
        historial_win.title("Historial de Evaluaciones")
        historial_win.geometry("600x400")
        
        # Crear treeview para mostrar historial
        columns = ("Fecha", "Puntaje", "Decisión", "Monto", "Ingresos", "Deudas")
        tree = ttk.Treeview(historial_win, columns=columns, show="headings")
        
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=100)
            
        for evaluacion in self.historial_evaluaciones:
            tree.insert("", tk.END, values=(
                evaluacion["fecha"],
                evaluacion["puntaje"],
                evaluacion["decision"],
                f"${evaluacion['monto']:,.2f}",
                f"${evaluacion['ingresos']:,.2f}",
                f"${evaluacion['deudas']:,.2f}"
            ))
            
        tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Botón para cerrar
        ttk.Button(historial_win, text="Cerrar", command=historial_win.destroy).pack(pady=10)
        
    def guardar_evaluacion(self):
        """Guarda la evaluación actual en un archivo JSON"""
        if not self.resultados_text.get(1.0, tk.END).strip():
            messagebox.showerror("Error", "No hay evaluación para guardar")
            return
            
        evaluacion_data = {
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "datos_solicitante": {
                "historial_crediticio": self.historial_crediticio.get(),
                "edad": self.edad.get(),
                "anos_empleo": self.empleo_anos.get(),
                "ingresos_mensuales": self.ingresos_mensuales.get(),
                "deudas_mensuales": self.deudas_mensuales.get()
            },
            "prestamo_solicitado": {
                "monto": self.monto_prestamo.get(),
                "plazo_meses": self.plazo_meses.get()
            },
            "resultado": self.resultados_text.get(1.0, tk.END)
        }
        
        try:
            filename = f"evaluacion_credito_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(evaluacion_data, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("Éxito", f"Evaluación guardada en {filename}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar la evaluación: {str(e)}")

def main():
    root = tk.Tk()
    app = CreditScoreSimulator(root)
    root.mainloop()

if __name__ == "__main__":
    main()