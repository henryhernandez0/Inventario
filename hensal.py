import os
import sys
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

APP_TITLE = "Hensal"


def obtener_ruta_base() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DB_FILE = os.path.join(obtener_ruta_base(), "hensal.db")


# -----------------------------
# Base de datos
# -----------------------------
def conectar():
    return sqlite3.connect(DB_FILE)


def asegurar_esquema():
    with conectar() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS productos (
                referencia TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                costo REAL NOT NULL DEFAULT 0,
                precio_venta REAL NOT NULL DEFAULT 0,
                cantidad INTEGER NOT NULL DEFAULT 0,
                vendidos INTEGER NOT NULL DEFAULT 0,
                ingresos REAL NOT NULL DEFAULT 0,
                costo_vendido REAL NOT NULL DEFAULT 0
            )
            """
        )

        cur.execute("PRAGMA table_info(productos)")
        columnas = {fila[1] for fila in cur.fetchall()}
        if "vendidos" not in columnas:
            cur.execute("ALTER TABLE productos ADD COLUMN vendidos INTEGER NOT NULL DEFAULT 0")
        if "ingresos" not in columnas:
            cur.execute("ALTER TABLE productos ADD COLUMN ingresos REAL NOT NULL DEFAULT 0")
        if "costo_vendido" not in columnas:
            cur.execute("ALTER TABLE productos ADD COLUMN costo_vendido REAL NOT NULL DEFAULT 0")

        conn.commit()


def normalizar(texto: str) -> str:
    return texto.strip()


def formatear_dinero(valor):
    try:
        n = float(valor)
    except Exception:
        n = 0.0
    return f"${n:,.0f}"


def buscar_producto(consulta: str):
    consulta = normalizar(consulta)
    if not consulta:
        return []

    with conectar() as conn:
        cur = conn.cursor()
        for sql, param in [
            (
                "SELECT referencia, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido FROM productos WHERE lower(referencia) = lower(?)",
                (consulta,),
            ),
            (
                "SELECT referencia, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido FROM productos WHERE lower(nombre) = lower(?)",
                (consulta,),
            ),
            (
                "SELECT referencia, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido FROM productos WHERE lower(nombre) LIKE lower(?) ORDER BY nombre COLLATE NOCASE",
                (f"%{consulta}%",),
            ),
        ]:
            cur.execute(sql, param)
            filas = cur.fetchall()
            if filas:
                return filas
        return []


def obtener_todos():
    with conectar() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT referencia, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido FROM productos ORDER BY nombre COLLATE NOCASE"
        )
        return cur.fetchall()


def guardar_producto(referencia: str, nombre: str, costo: float, precio_venta: float, cantidad: int):
    with conectar() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO productos (referencia, nombre, costo, precio_venta, cantidad)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(referencia) DO UPDATE SET
                nombre = excluded.nombre,
                costo = excluded.costo,
                precio_venta = excluded.precio_venta,
                cantidad = excluded.cantidad
            """,
            (referencia, nombre, costo, precio_venta, cantidad),
        )
        conn.commit()


def actualizar_cantidad_por_consulta(consulta: str, delta: int):
    coincidencias = buscar_producto(consulta)
    if not coincidencias:
        messagebox.showerror("Hensal", "No se encontró ningún producto con ese nombre o referencia.")
        return

    if len(coincidencias) > 1:
        nombres = "\n".join([f"{r[0]} - {r[1]}" for r in coincidencias[:10]])
        messagebox.showerror(
            "Hensal",
            "Hay varias coincidencias. Escribe la referencia exacta.\n\n" + nombres,
        )
        return

    referencia, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido = coincidencias[0]
    nueva_cantidad = cantidad + delta

    if nueva_cantidad < 0:
        messagebox.showerror("Hensal", "No hay suficiente inventario para esa venta.")
        return

    nuevo_vendidos = vendidos
    nuevos_ingresos = ingresos
    nuevo_costo_vendido = costo_vendido

    if delta < 0:
        cantidad_vendida = abs(delta)
        nuevo_vendidos += cantidad_vendida
        nuevos_ingresos += float(precio_venta) * cantidad_vendida
        nuevo_costo_vendido += float(costo) * cantidad_vendida

    with conectar() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE productos
            SET cantidad = ?, vendidos = ?, ingresos = ?, costo_vendido = ?
            WHERE referencia = ?
            """,
            (nueva_cantidad, nuevo_vendidos, nuevos_ingresos, nuevo_costo_vendido, referencia),
        )
        conn.commit()

    refrescar_tabla()

    if delta < 0:
        messagebox.showinfo("Hensal", f"Venta registrada.\n\n{nombre}\nQuedan: {nueva_cantidad}")
    else:
        messagebox.showinfo("Hensal", f"Inventario sumado.\n\n{nombre}\nQuedan: {nueva_cantidad}")


def eliminar_por_consulta(consulta: str):
    coincidencias = buscar_producto(consulta)
    if not coincidencias:
        messagebox.showerror("Hensal", "No se encontró ningún producto con ese nombre o referencia.")
        return

    if len(coincidencias) > 1:
        nombres = "\n".join([f"{r[0]} - {r[1]}" for r in coincidencias[:10]])
        messagebox.showerror(
            "Hensal",
            "Hay varias coincidencias. Escribe la referencia exacta.\n\n" + nombres,
        )
        return

    referencia, nombre, *_ = coincidencias[0]
    if not messagebox.askyesno("Hensal", f"¿Eliminar '{nombre}' ({referencia})?"):
        return

    with conectar() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM productos WHERE referencia = ?", (referencia,))
        conn.commit()

    refrescar_tabla()
    messagebox.showinfo("Hensal", f"Producto eliminado: {nombre}")


# -----------------------------
# Resumen
# -----------------------------
def calcular_resumen():
    productos = obtener_todos()
    total_unidades = 0
    total_vendidos = 0
    inventario_costo = 0.0
    ingresos = 0.0

    for _, _, costo, precio_venta, cantidad, vendidos, total_ingresos, _ in productos:
        total_unidades += int(cantidad)
        total_vendidos += int(vendidos)
        inventario_costo += float(costo) * int(cantidad)
        ingresos += float(total_ingresos)

    return len(productos), total_unidades, total_vendidos, inventario_costo, ingresos


# -----------------------------
# UI helpers
# -----------------------------
def refrescar_estado():
    total_productos, total_unidades, total_vendidos, inventario_costo, ingresos = calcular_resumen()
    estado_var.set(
        f"Productos: {total_productos}   |   Unidades: {total_unidades}   |   Vendidos: {total_vendidos}   |   Ingresos: {formatear_dinero(ingresos)}"
    )

    total_productos_var.set(str(total_productos))
    total_unidades_var.set(str(total_unidades))
    vendidos_total_var.set(str(total_vendidos))
    inventario_costo_var.set(formatear_dinero(inventario_costo))
    ingresos_total_var.set(formatear_dinero(ingresos))


def refrescar_tabla(*_):
    filtro = normalizar(busqueda_lista_var.get()).lower()

    for item in tree.get_children():
        tree.delete(item)

    for referencia, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido in obtener_todos():
        if filtro and filtro not in referencia.lower() and filtro not in nombre.lower():
            continue

        ganancia_real = float(ingresos) - float(costo_vendido)
        tag = "positivo" if ganancia_real >= 0 else "negativo"
        tree.insert(
            "",
            tk.END,
            values=(
                referencia,
                nombre,
                formatear_dinero(costo),
                formatear_dinero(precio_venta),
                cantidad,
                formatear_dinero(ganancia_real),
            ),
            tags=(tag,),
        )

    refrescar_estado()


def limpiar_formulario():
    entry_referencia.delete(0, tk.END)
    entry_nombre.delete(0, tk.END)
    entry_costo.delete(0, tk.END)
    entry_precio_venta.delete(0, tk.END)
    entry_cantidad.delete(0, tk.END)
    entry_busqueda.delete(0, tk.END)
    entry_movimiento.delete(0, tk.END)
    entry_referencia.insert(0, "01")


def leer_formulario():
    referencia = normalizar(entry_referencia.get())
    nombre = normalizar(entry_nombre.get())
    costo_txt = normalizar(entry_costo.get()).replace(",", ".")
    precio_venta_txt = normalizar(entry_precio_venta.get()).replace(",", ".")
    cantidad_txt = normalizar(entry_cantidad.get())

    if not referencia:
        raise ValueError("La referencia es obligatoria.")
    if not nombre:
        raise ValueError("El nombre es obligatorio.")

    try:
        costo = float(costo_txt)
    except ValueError:
        raise ValueError("El costo debe ser un número válido.")

    try:
        precio_venta = float(precio_venta_txt)
    except ValueError:
        raise ValueError("El precio de venta debe ser un número válido.")

    try:
        cantidad = int(cantidad_txt)
    except ValueError:
        raise ValueError("La cantidad debe ser un número entero.")

    if costo < 0 or precio_venta < 0 or cantidad < 0:
        raise ValueError("Costo, precio y cantidad no pueden ser negativos.")

    return referencia, nombre, costo, precio_venta, cantidad


def guardar_desde_formulario():
    try:
        referencia, nombre, costo, precio_venta, cantidad = leer_formulario()
    except ValueError as e:
        messagebox.showerror("Hensal", str(e))
        return

    guardar_producto(referencia, nombre, costo, precio_venta, cantidad)
    refrescar_tabla()
    messagebox.showinfo("Hensal", f"Producto guardado: {nombre}")


def obtener_consulta_activa():
    consulta = normalizar(entry_busqueda.get())
    if consulta:
        return consulta

    seleccion = tree.selection()
    if seleccion:
        values = tree.item(seleccion[0], "values")
        if values:
            return values[0]

    return normalizar(entry_referencia.get())


def seleccionar_primero_si_hay():
    items = tree.get_children()
    if items:
        tree.selection_set(items[0])
        tree.see(items[0])
        cargar_seleccion(None)


def buscar_y_seleccionar():
    consulta = normalizar(entry_busqueda.get())
    if not consulta:
        messagebox.showerror("Hensal", "Escribe una referencia o un nombre para buscar.")
        return

    coincidencias = buscar_producto(consulta)
    if not coincidencias:
        messagebox.showerror("Hensal", "No se encontró ningún producto.")
        return

    refrescar_tabla()

    # En la lista, intenta seleccionar la coincidencia exacta si existe.
    ref_objetivo = coincidencias[0][0]
    for item in tree.get_children():
        values = tree.item(item, "values")
        if values and values[0] == ref_objetivo:
            tree.selection_set(item)
            tree.see(item)
            cargar_seleccion(None)
            break

    if len(coincidencias) > 1:
        messagebox.showinfo("Hensal", "Hay varias coincidencias. Se mostró la primera; usa la referencia para mayor precisión.")


def vender():
    consulta = obtener_consulta_activa()
    if not consulta:
        messagebox.showerror("Hensal", "Escribe una referencia o nombre, o selecciona un producto.")
        return

    try:
        cantidad = int(normalizar(entry_movimiento.get()))
    except ValueError:
        messagebox.showerror("Hensal", "Escribe una cantidad válida para vender.")
        return

    if cantidad <= 0:
        messagebox.showerror("Hensal", "La cantidad debe ser mayor que cero.")
        return

    actualizar_cantidad_por_consulta(consulta, -cantidad)


def sumar_inventario():
    consulta = obtener_consulta_activa()
    if not consulta:
        messagebox.showerror("Hensal", "Escribe una referencia o nombre, o selecciona un producto.")
        return

    try:
        cantidad = int(normalizar(entry_movimiento.get()))
    except ValueError:
        messagebox.showerror("Hensal", "Escribe una cantidad válida para sumar.")
        return

    if cantidad <= 0:
        messagebox.showerror("Hensal", "La cantidad debe ser mayor que cero.")
        return

    actualizar_cantidad_por_consulta(consulta, cantidad)


def eliminar():
    consulta = obtener_consulta_activa()
    if not consulta:
        messagebox.showerror("Hensal", "Escribe una referencia o nombre, o selecciona un producto.")
        return

    eliminar_por_consulta(consulta)


def cargar_seleccion(event):
    seleccion = tree.selection()
    if not seleccion:
        return

    values = tree.item(seleccion[0], "values")
    if not values:
        return

    referencia = values[0]
    coincidencias = buscar_producto(referencia)
    if not coincidencias:
        return

    ref, nombre, costo, precio_venta, cantidad, vendidos, ingresos, costo_vendido = coincidencias[0]

    entry_referencia.delete(0, tk.END)
    entry_referencia.insert(0, ref)
    entry_nombre.delete(0, tk.END)
    entry_nombre.insert(0, nombre)
    entry_costo.delete(0, tk.END)
    entry_costo.insert(0, str(costo))
    entry_precio_venta.delete(0, tk.END)
    entry_precio_venta.insert(0, str(precio_venta))
    entry_cantidad.delete(0, tk.END)
    entry_cantidad.insert(0, str(cantidad))
    entry_busqueda.delete(0, tk.END)
    entry_busqueda.insert(0, ref)


# -----------------------------
# Ventana principal
# -----------------------------
asegurar_esquema()

root = tk.Tk()
root.title(APP_TITLE)
root.geometry("1220x760")
root.minsize(1120, 700)
root.configure(bg="#fff6fb")

style = ttk.Style()
style.theme_use("clam")
style.configure("TFrame", background="#fff6fb")
style.configure("TLabel", background="#fff6fb", foreground="#6b2143", font=("Segoe UI", 10))
style.configure("Title.TLabel", font=("Segoe UI", 28, "bold"), foreground="#8a2757", background="#fff6fb")
style.configure("Subtitle.TLabel", font=("Segoe UI", 10), foreground="#b0708a", background="#fff6fb")
style.configure("Card.TFrame", background="#ffffff")
style.configure("CardTitle.TLabel", font=("Segoe UI", 12, "bold"), foreground="#8a2757", background="#ffffff")
style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=9)
style.configure(
    "Treeview",
    background="#fffafd",
    fieldbackground="#fffafd",
    foreground="#6b2143",
    rowheight=32,
)
style.configure(
    "Treeview.Heading",
    background="#f9c7da",
    foreground="#6b2143",
    font=("Segoe UI", 10, "bold"),
)
style.map("TButton", background=[("active", "#f4a9c6")])

# Header
header = ttk.Frame(root, style="TFrame")
header.pack(fill="x", padx=20, pady=(18, 10))

left_header = ttk.Frame(header, style="TFrame")
left_header.pack(side="left", fill="x", expand=True)

ttk.Label(left_header, text="Hensal", style="Title.TLabel").pack(anchor="w")

estado_var = tk.StringVar(value="Cargando...")
ttk.Label(header, textvariable=estado_var, style="Subtitle.TLabel").pack(anchor="e")

# Resumen superior
summary = ttk.Frame(root, style="Card.TFrame", padding=14)
summary.pack(fill="x", padx=20, pady=(0, 12))
summary.columnconfigure((0, 1, 2, 3, 4), weight=1)

total_productos_var = tk.StringVar(value="0")
total_unidades_var = tk.StringVar(value="0")
vendidos_total_var = tk.StringVar(value="0")
inventario_costo_var = tk.StringVar(value="$0")
ingresos_total_var = tk.StringVar(value="$0")

cards = [
    ("Productos", total_productos_var),
    ("Unidades", total_unidades_var),
    ("Vendidos", vendidos_total_var),
    ("Costo inventario", inventario_costo_var),
    ("Ingresos", ingresos_total_var),
]

for i, (titulo, variable) in enumerate(cards):
    card = ttk.Frame(summary, style="Card.TFrame", padding=10)
    card.grid(row=0, column=i, sticky="nsew", padx=5)
    ttk.Label(card, text=titulo, style="Subtitle.TLabel").pack(anchor="w")
    ttk.Label(card, textvariable=variable, style="CardTitle.TLabel").pack(anchor="w", pady=(6, 0))

# Layout principal
main = ttk.Frame(root)
main.pack(fill="both", expand=True, padx=20, pady=10)
main.columnconfigure(0, weight=1)
main.columnconfigure(1, weight=1)
main.columnconfigure(2, weight=2)
main.rowconfigure(0, weight=1)

# Panel izquierdo: registrar
form_card = ttk.Frame(main, style="Card.TFrame", padding=16)
form_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
form_card.columnconfigure(1, weight=1)

ttk.Label(form_card, text="Registrar producto", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

fields = [
    ("Referencia", "01"),
    ("Nombre", "..."),
    ("Costo", "..."),
    ("Precio de venta", "..."),
    ("Cantidad", "..."),
]
entries = []
for i, (texto, placeholder) in enumerate(fields, start=1):
    ttk.Label(form_card, text=texto, style="TLabel").grid(row=i, column=0, sticky="w", pady=7, padx=(0, 10))
    entry = ttk.Entry(form_card, font=("Segoe UI", 10))
    entry.grid(row=i, column=1, sticky="ew", pady=7)
    entry.insert(0, placeholder)
    entries.append(entry)

entry_referencia, entry_nombre, entry_costo, entry_precio_venta, entry_cantidad = entries

btns = ttk.Frame(form_card, style="Card.TFrame")
btns.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(12, 0))
btns.columnconfigure((0, 1), weight=1)

ttk.Button(btns, text="Guardar / Actualizar", command=guardar_desde_formulario).grid(row=0, column=0, sticky="ew", padx=(0, 6))
ttk.Button(btns, text="Limpiar", command=limpiar_formulario).grid(row=0, column=1, sticky="ew", padx=(6, 0))

# Panel central: acciones rápidas
action_card = ttk.Frame(main, style="Card.TFrame", padding=16)
action_card.grid(row=0, column=1, sticky="nsew", padx=(0, 12))
action_card.columnconfigure(1, weight=1)

ttk.Label(action_card, text="Vender o sumar inventario", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

ttk.Label(action_card, text="Referencia o nombre", style="TLabel").grid(row=1, column=0, sticky="w", pady=7, padx=(0, 10))
entry_busqueda = ttk.Entry(action_card, font=("Segoe UI", 10))
entry_busqueda.grid(row=1, column=1, sticky="ew", pady=7)

ttk.Label(action_card, text="Cantidad", style="TLabel").grid(row=2, column=0, sticky="w", pady=7, padx=(0, 10))
entry_movimiento = ttk.Entry(action_card, font=("Segoe UI", 10))
entry_movimiento.grid(row=2, column=1, sticky="ew", pady=7)

btns2 = ttk.Frame(action_card, style="Card.TFrame")
btns2.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
btns2.columnconfigure((0, 1), weight=1)

ttk.Button(btns2, text="Buscar", command=buscar_y_seleccionar).grid(row=0, column=0, sticky="ew", padx=(0, 6))
ttk.Button(btns2, text="Vender", command=vender).grid(row=0, column=1, sticky="ew", padx=(6, 0))

ttk.Button(btns2, text="Sumar inventario", command=sumar_inventario).grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(8, 0))
ttk.Button(btns2, text="Eliminar", command=eliminar).grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(8, 0))

# Panel derecho: inventario
list_card = ttk.Frame(main, style="Card.TFrame", padding=16)
list_card.grid(row=0, column=2, sticky="nsew")
list_card.rowconfigure(2, weight=1)
list_card.columnconfigure(0, weight=1)

ttk.Label(list_card, text="Inventario guardado", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 10))

ttk.Label(list_card, text="Buscar por referencia o nombre", style="TLabel").grid(row=1, column=0, sticky="w")
busqueda_lista_var = tk.StringVar()
busqueda_lista = ttk.Entry(list_card, textvariable=busqueda_lista_var, font=("Segoe UI", 10))
busqueda_lista.grid(row=1, column=0, sticky="ew", pady=(24, 10))
busqueda_lista_var.trace_add("write", refrescar_tabla)

columns = ("referencia", "nombre", "costo", "venta", "cantidad", "ganancia")
tree = ttk.Treeview(list_card, columns=columns, show="headings", selectmode="browse")
tree.grid(row=2, column=0, sticky="nsew")

tree.heading("referencia", text="Referencia")
tree.heading("nombre", text="Nombre")
tree.heading("costo", text="Costo")
tree.heading("venta", text="Venta")
tree.heading("cantidad", text="Cantidad")
tree.heading("ganancia", text="Ganancia real")

tree.column("referencia", width=90, anchor="center")
tree.column("nombre", width=220, anchor="w")
tree.column("costo", width=100, anchor="e")
tree.column("venta", width=100, anchor="e")
tree.column("cantidad", width=90, anchor="center")
tree.column("ganancia", width=120, anchor="e")

tree.tag_configure("positivo", foreground="#16a34a")
tree.tag_configure("negativo", foreground="#dc2626")

scroll = ttk.Scrollbar(list_card, orient="vertical", command=tree.yview)
tree.configure(yscrollcommand=scroll.set)
scroll.grid(row=2, column=1, sticky="ns")

tree.bind("<<TreeviewSelect>>", cargar_seleccion)

bottom = ttk.Frame(root)
bottom.pack(fill="x", padx=20, pady=(0, 14))

ttk.Button(bottom, text="Refrescar lista", command=refrescar_tabla).pack(side="left")

ttk.Label(bottom, text="Tip: usa referencias cortas y únicas, por ejemplo 01, 02, 03...", style="Subtitle.TLabel").pack(side="right")

refrescar_tabla()
root.mainloop()


