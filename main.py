import discord
import secrets
from discord import app_commands
from discord.ext import commands
import sqlite3
from datetime import datetime
from flask import Flask
from threading import Thread

# ========= KEEP ALIVE PARA REPLIT ============
app = Flask('')

@app.route('/')
def home():
    return "Bot de Natura activo!"

def run():
    app.run(host="0.0.0.0", port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# ========= BASE DE DATOS =====================
conn = sqlite3.connect("natura.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL
)
""")


cursor.execute("""
CREATE TABLE IF NOT EXISTS stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo INTEGER NOT NULL,
    cantidad INTEGER NOT NULL
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS pedidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente TEXT NOT NULL,
    fecha TEXT NOT NULL
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS pedido_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id INTEGER NOT NULL,
    codigo TEXT NOT NULL,
    cantidad INTEGER NOT NULL,
    precio REAL NOT NULL,
    tipo TEXT NOT NULL
)
""")

conn.commit()

# ============ BOT =========================
intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"Bot iniciado como {bot.user}")

# ============ CLIENTES ====================

@bot.tree.command(name="cliente_agregar", description="Agregar un cliente nuevo")
async def cliente_agregar(interaction: discord.Interaction, nombre: str):
    try:
        cursor.execute("INSERT INTO clientes (nombre) VALUES (?)", (nombre,))
        conn.commit()
        await interaction.response.send_message(f"Cliente **{nombre}** agregado.")
    except sqlite3.IntegrityError:
        await interaction.response.send_message(f"El cliente **{nombre}** ya existe.") #IntegrityError:

@bot.tree.command(name="cliente_eliminar", description="Eliminar un cliente por nombre")
async def cliente_eliminar(interaction: discord.Interaction, nombre: str):
    cursor.execute("DELETE FROM clientes WHERE nombre = ?", (nombre,))
    conn.commit()
    await interaction.response.send_message(f"Cliente **{nombre}** eliminado.")

@bot.tree.command(name="clientes_ver", description="Ver lista de clientes")
async def cliente_eliminar(interaction: discord.Interaction):
    cursor.execute("SELECT nombre FROM clientes")
    clientes = cursor.fetchall()
    conn.commit()

    if not clientes:
        await interaction.response.send_message("No hay clientes.")
        return

    mensaje = "**🙍‍♂️ CLIENTES:**\n\n"
    for cliente in clientes:
        mensaje += f"- **{cliente[0]}** \n"

    await interaction.response.send_message(mensaje)

# ============ STOCK ========================

@bot.tree.command(name="stock_agregar", description="Agregar un producto al stock")
async def stock_agregar(interaction: discord.Interaction, codigo: str, cantidad: int):
    try:
        cursor.execute("SELECT codigo FROM productos WHERE codigo = ?",(codigo,))
        result = cursor.fetchall()

        if not result:
            await interaction.response.send_message(f"❌Producto **{codigo}** no existe.")
            return
        
        for i in range(cantidad):
            cursor.execute("INSERT INTO stock (codigo) VALUES (?)",(codigo,))
            conn.commit()
        await interaction.response.send_message(f"✅Producto **{codigo}** agregado al stock.")
    except Exception as e:
        print(e)

@bot.tree.command(name="stock_eliminar", description="Eliminar producto del stock por código")
async def stock_eliminar(interaction: discord.Interaction, codigo: str):
    cursor.execute("DELETE FROM stock WHERE id =(SELECT id FROM stock WHERE codigo = ? LIMIT 1)", (codigo,))
    conn.commit()
    await interaction.response.send_message(f"Producto con código **{codigo}** eliminado del stock.")

@bot.tree.command(name="stock_ver", description="Ver lista de productos en stock")
async def stock_ver(interaction: discord.Interaction):
    cursor.execute("SELECT codigo, COUNT(*) AS Cantidad FROM stock GROUP BY codigo")
    cursor.execute("""SELECT 
                         p.codigo,
                        p.nombre,
                   COUNT(s.codigo) AS cantidad
                      FROM stock s JOIN productos p ON p.codigo = s.codigo GROUP BY p.codigo, p.nombre""")
    datos = cursor.fetchall()

    if not datos:
        await interaction.response.send_message("No hay productos en stock.")
        return

    mensaje = "**📦 STOCK DISPONIBLE:**\n\n"
    for codigo, nombre, cantidad in datos:
        mensaje += f"- **{nombre}** (Código: {codigo}) — **Cant:** {cantidad}\n"

    await send_by_lines(interaction, mensaje)

@bot.tree.command(name="producto_buscar", description="Buscar producto por nombre")
async def producto_buscar(interaction: discord.Interaction, nombre: str):
    cursor.execute("SELECT codigo, nombre FROM productos WHERE nombre LIKE ? ORDER BY codigo", (f"%{nombre}%",))
    resultados = cursor.fetchall()

    if not resultados:
        await interaction.response.send_message("No se encontraron productos.")
        return

    msg = "**🔍 RESULTADOS:**\n\n"
    for codigo, nombre in resultados:
        msg += f"- **{nombre}** (Código: {codigo}) \n"

    await send_by_lines(interaction, msg)

# ============ PEDIDOS ========================

@bot.tree.command(name="pedido_nuevo", description="Crear un pedido vacío para un cliente")
async def pedido_nuevo(interaction: discord.Interaction, cliente: str):
    cursor.execute("SELECT * FROM clientes WHERE nombre = ?",(cliente,))
    clientes = cursor.fetchall()

    if not clientes:
        cursor.execute("INSERT INTO clientes (nombre) VALUES (?)",(cliente,))

    cursor.execute("SELECT id FROM clientes WHERE LOWER(nombre) = ? LIMIT 1",(cliente.lower(),))
    id_cliente = cursor.fetchall()[0][0]

    fecha = datetime.now().strftime("%d/%m/%Y %H:%M")
    cursor.execute("INSERT INTO pedidos (cliente_id, fecha) VALUES (?, ?)", (id_cliente, fecha))
    conn.commit()

    pedido_id = cursor.lastrowid

    await interaction.response.send_message(f"Pedido creado para **{cliente}**. ID del pedido: **{pedido_id}** \n Agrega los productos...")

@bot.tree.command(name="pedido_agregar_item", description="Agregar producto a un pedido existente")
async def pedido_agregar_item(
    interaction: discord.Interaction,
    codigo: str,
    cantidad: int,
    precio: float,
    tipo: str
):
    if tipo.lower() not in ["stock", "consultoria"]:
        await interaction.response.send_message("El tipo debe ser **stock** o **consultoria**.")
        return

    cursor.execute("SELECT p.id, c.nombre FROM pedidos p JOIN clientes c ON p.cliente_id = c.id ORDER BY p.id DESC LIMIT 1")
    result = cursor.fetchall()[0]
    pedido_id = result[0]
    nombre = result[1]
    precioTotal = 0
    cursor.execute("""
        INSERT INTO pedido_items (pedido_id, producto_cod, cantidad, precio, tipo)
        VALUES (?, ?, ?, ?, ?)
    """, (pedido_id, codigo, cantidad, precio, tipo))
    
    cursor.execute("SELECT producto_cod, cantidad, precio, tipo FROM pedido_items WHERE pedido_id = ?",(pedido_id,))
    productos = cursor.fetchall()

    msg = f"📦**PEDIDO {pedido_id}:**\n **Cliente: {nombre}**\n\n"

    for producto_cod, cantidad, precio, tipo in productos:
        precioTotal += precio*cantidad
        msg += f"- **{cantidad}x** Código **({producto_cod})**: ${precio} — *{tipo}*\n"

    msg += f"**Total: ${precioTotal}.-**"
    conn.commit()

    await interaction.response.send_message(msg)

@bot.tree.command(name="pedido_ver", description="Ver un pedido con sus productos")
async def pedido_ver(interaction: discord.Interaction, pedido_id: int):
    cursor.execute("SELECT cliente, fecha FROM pedidos WHERE id = ?", (pedido_id,))
    pedido = cursor.fetchone()

    if not pedido:
        await interaction.response.send_message("No existe ese pedido.")
        return

    cliente, fecha = pedido

    cursor.execute("SELECT p.id, c.nombre FROM pedidos p JOIN clientes c ON p.cliente_id = c.id ORDER BY p.id DESC LIMIT 1 WHERE p.id = ?",(pedido_id,))
    result = cursor.fetchall()[0]
    pedido_id = result[0]
    nombre = result[1]

    msg = f"📦 **PEDIDO {pedido_id}**\nCliente: **{cliente}**\nFecha: {fecha}\n\n"

    if not items:
        msg += "Este pedido no tiene productos aún."
        await interaction.response.send_message(msg)
        return

    for codigo, cantidad, precio, tipo in items:
        msg += f"- {cantidad}x {codigo} — ${precio} — *{tipo}*\n"

    await interaction.response.send_message(msg)

@bot.tree.command(name="pedidos_ver", description="Ver todos los pedidos")
async def pedidos_ver(interaction: discord.Interaction):
    cursor.execute("SELECT id, cliente, fecha FROM pedidos")
    pedidos = cursor.fetchall()

    if not pedidos:
        await interaction.response.send_message("No hay pedidos cargados.")
        return

    msg = "**📜 LISTA DE PEDIDOS:**\n\n"
    for id_, cliente, fecha in pedidos:
        msg += f"- **ID {id_}** — {cliente} — {fecha}\n"

    await interaction.response.send_message(msg)

@bot.tree.command(name="pedido_eliminar", description="Eliminar un pedido y sus productos")
async def pedido_eliminar(interaction: discord.Interaction, pedido_id: int):
    cursor.execute("DELETE FROM pedido_items WHERE pedido_id = ?", (pedido_id,))
    cursor.execute("DELETE FROM pedidos WHERE id = ?", (pedido_id,))
    conn.commit()

    await interaction.response.send_message(f"Pedido **{pedido_id}** eliminado.")

async def send_by_lines(interaction, text, lines_per_message=20):
    lineas = text.split("\n")

    first = True
    for i in range(0, len(lineas), lines_per_message):
        chunk = "\n".join(lineas[i:i+lines_per_message])

        if len(chunk) > 2000:
            partes = [chunk[j:j+2000] for j in range(0, len(chunk), 2000)]
        else:
            partes = [chunk]

        for p in partes:
            if first:
                await interaction.response.send_message(p)
                first = False
            else:
                await interaction.channel.send(p)


# ============ START BOT + KEEP ALIVE ============
#keep_alive()
bot.run(secrets.token)
