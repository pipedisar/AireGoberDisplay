import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime

# Register adapters for numpy types
sqlite3.register_adapter(np.int64, int)
sqlite3.register_adapter(np.int32, int)
sqlite3.register_adapter(np.float64, float)

DB_PATH = 'data/database.db'

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    c = conn.cursor()

    # Tabla Proveedor
    c.execute('''
        CREATE TABLE IF NOT EXISTS proveedor (
            id_proveedor INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_rz TEXT NOT NULL,
            cc_nit TEXT NOT NULL UNIQUE
        )
    ''')

    # Tabla Usuario
    c.execute('''
        CREATE TABLE IF NOT EXISTS usuario (
            id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cargo TEXT,
            nombre_usuario TEXT NOT NULL UNIQUE,
            pass TEXT NOT NULL,
            rol TEXT NOT NULL,
            email TEXT,
            celular TEXT
        )
    ''')

    # Tabla Contrato
    c.execute('''
        CREATE TABLE IF NOT EXISTS contrato (
            id_contrato INTEGER PRIMARY KEY AUTOINCREMENT,
            id_proveedor INTEGER,
            id_usuario INTEGER,
            concepto_pc TEXT,
            n_contrato TEXT NOT NULL UNIQUE,
            objeto TEXT,
            valor_total REAL,
            FOREIGN KEY (id_proveedor) REFERENCES proveedor (id_proveedor),
            FOREIGN KEY (id_usuario) REFERENCES usuario (id_usuario)
        )
    ''')

    # Tabla Posicion
    c.execute('''
        CREATE TABLE IF NOT EXISTS posicion (
            id_posicion INTEGER PRIMARY KEY AUTOINCREMENT,
            id_contrato INTEGER,
            numero INTEGER,
            vigencia INTEGER,
            rpc TEXT,
            cdp TEXT,
            meta_area_funcional TEXT,
            proyecto_inv_producto TEXT,
            fondo TEXT,
            cppet TEXT,
            entidad TEXT,
            actividad TEXT,
            valor_posicion REAL DEFAULT 0,
            borrado BOOLEAN DEFAULT 0,
            FOREIGN KEY (id_contrato) REFERENCES contrato (id_contrato)
        )
    ''')

    # Tabla Reportes
    c.execute('''
        CREATE TABLE IF NOT EXISTS reportes (
            id_reporte INTEGER PRIMARY KEY AUTOINCREMENT,
            id_posicion INTEGER,
            fecha_reporte TIMESTAMP,
            usuario_creador INTEGER,
            mes_reportado TEXT,
            año_reportado INTEGER,
            cantidad_reportada REAL,
            unidades TEXT,
            cantidad REAL,
            descripcion TEXT,
            borrado BOOLEAN DEFAULT 0,
            fecha_modificado TIMESTAMP,
            usuario_modificador INTEGER,
            FOREIGN KEY (id_posicion) REFERENCES posicion (id_posicion),
            FOREIGN KEY (usuario_creador) REFERENCES usuario (id_usuario),
            FOREIGN KEY (usuario_modificador) REFERENCES usuario (id_usuario)
        )
    ''')

    # Migration for existing reportes table
    try:
        c.execute("SELECT unidades FROM reportes LIMIT 1")
    except sqlite3.OperationalError:
        try:
            c.execute("ALTER TABLE reportes ADD COLUMN unidades TEXT")
            c.execute("ALTER TABLE reportes ADD COLUMN cantidad REAL")
            c.execute("ALTER TABLE reportes ADD COLUMN descripcion TEXT")
        except:
            pass

    # Tabla Auditoria
    c.execute('''
        CREATE TABLE IF NOT EXISTS auditoria (
            id_auditoria INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TIMESTAMP,
            id_usuario INTEGER,
            accion TEXT,
            tabla TEXT,
            detalle TEXT,
            FOREIGN KEY (id_usuario) REFERENCES usuario (id_usuario)
        )
    ''')

    # --- Migrations for 'borrado' column ---
    tables_to_check = ['proveedor', 'usuario', 'contrato', 'posicion']
    for table in tables_to_check:
        try:
            c.execute(f"SELECT borrado FROM {table} LIMIT 1")
        except sqlite3.OperationalError:
            try:
                c.execute(f"ALTER TABLE {table} ADD COLUMN borrado BOOLEAN DEFAULT 0")
                print(f"Columna 'borrado' agregada a tabla {table}")
            except Exception as e:
                print(f"Error migrando tabla {table}: {e}")

    # --- Migration for 'valor_posicion' ---
    try:
        c.execute("SELECT valor_posicion FROM posicion LIMIT 1")
    except sqlite3.OperationalError:
        try:
            c.execute("ALTER TABLE posicion ADD COLUMN valor_posicion REAL DEFAULT 0")
            print("Columna 'valor_posicion' agregada a tabla posicion")
        except Exception as e:
            print(f"Error migrando tabla posicion (valor_posicion): {e}")

    # Default Admin User
    c.execute("SELECT * FROM usuario WHERE nombre_usuario = 'admin'")
    if not c.fetchone():
        c.execute('''
            INSERT INTO usuario (nombre, cargo, nombre_usuario, pass, rol, email, celular)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', ('admin', 'admin', 'admin', 'admin', 'admin', None, None))

    conn.commit()
    conn.close()

# --- Authentication ---
def check_login(username, password):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM usuario WHERE nombre_usuario = ? AND pass = ?", (username, password))
    user = c.fetchone()
    conn.close()
    return user

# --- Create (Insert) ---
def create_usuario(nombre, cargo, nombre_usuario, password, rol, email, celular):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute('''
            INSERT INTO usuario (nombre, cargo, nombre_usuario, pass, rol, email, celular)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (nombre, cargo, nombre_usuario, password, rol, email, celular))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def create_proveedor(nombre_rz, cc_nit):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute('INSERT INTO proveedor (nombre_rz, cc_nit) VALUES (?, ?)', (nombre_rz, cc_nit))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def create_contrato(id_proveedor, id_usuario, concepto_pc, n_contrato, objeto):
    conn = get_connection()
    c = conn.cursor()
    try:
        # valor_total column still exists in DB but we ignore it or set to 0. 
        # Schema definition has it, so we can insert 0.
        c.execute('''
            INSERT INTO contrato (id_proveedor, id_usuario, concepto_pc, n_contrato, objeto, valor_total)
            VALUES (?, ?, ?, ?, ?, 0)
        ''', (id_proveedor, id_usuario, concepto_pc, n_contrato, objeto))
        contract_id = c.lastrowid
        conn.commit()
        return contract_id
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()

def create_posicion(id_contrato, numero, vigencia, rpc, cdp, meta_area_funcional, proyecto_inv_producto, fondo, cppet, entidad, actividad, valor):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO posicion (id_contrato, numero, vigencia, rpc, cdp, meta_area_funcional, proyecto_inv_producto, fondo, cppet, entidad, actividad, valor_posicion)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (id_contrato, numero, vigencia, rpc, cdp, meta_area_funcional, proyecto_inv_producto, fondo, cppet, entidad, actividad, valor))
    conn.commit()
    conn.close()

def create_reporte(id_posicion, usuario_creador, mes_reportado, año_reportado, cantidad_reportada, unidades, cantidad, descripcion):
    conn = get_connection()
    c = conn.cursor()
    fecha_actual = datetime.now()
    c.execute('''
        INSERT INTO reportes (id_posicion, usuario_creador, fecha_reporte, mes_reportado, año_reportado, cantidad_reportada, unidades, cantidad, descripcion, borrado)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
    ''', (id_posicion, usuario_creador, fecha_actual, mes_reportado, año_reportado, cantidad_reportada, unidades, cantidad, descripcion))
    conn.commit()
    conn.close()

# --- Read (Select) ---
def get_all_usuarios():
    conn = get_connection()
    df = pd.read_sql_query("SELECT * FROM usuario WHERE borrado = 0", conn)
    conn.close()
    return df

def get_all_proveedores():
    conn = get_connection()
    df = pd.read_sql_query("SELECT id_proveedor, nombre_rz, cc_nit FROM proveedor WHERE borrado = 0", conn)
    conn.close()
    return df

def get_available_years():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT DISTINCT año_reportado FROM reportes WHERE borrado = 0 ORDER BY año_reportado DESC")
    years = [row[0] for row in c.fetchall()]
    conn.close()
    return years

def get_contratos_dashboard(user_id=None, role='admin', year=None, filter_user_id=None):
    conn = get_connection()
    
    # Calculate total value from positions
    query = """
    SELECT 
        c.id_contrato,
        c.n_contrato,
        u.nombre as supervisor,
        COALESCE(SUM(p.valor_posicion), 0) as valor_total,
        c.objeto,
        pr.nombre_rz as proveedor_nombre,
        c.id_usuario
    FROM contrato c
    LEFT JOIN usuario u ON c.id_usuario = u.id_usuario
    LEFT JOIN proveedor pr ON c.id_proveedor = pr.id_proveedor
    LEFT JOIN posicion p ON c.id_contrato = p.id_contrato AND p.borrado = 0
    WHERE c.borrado = 0
    """
    
    params = []
    if role != 'admin' and user_id:
        query += " AND c.id_usuario = ?"
        params.append(user_id)

    if filter_user_id:
        query += " AND c.id_usuario = ?"
        params.append(filter_user_id)
        
    query += " GROUP BY c.id_contrato"
        
    df_contratos = pd.read_sql_query(query, conn, params=params)
    
    # Get payments
    query_pagos = """
    SELECT 
        c.id_contrato,
        r.mes_reportado,
        SUM(r.cantidad_reportada) as total_mes
    FROM reportes r
    JOIN posicion p ON r.id_posicion = p.id_posicion
    JOIN contrato c ON p.id_contrato = c.id_contrato
    WHERE r.borrado = 0
    """
    
    params_pagos = []
    if year:
        query_pagos += " AND r.año_reportado = ?"
        params_pagos.append(year)
        
    if role != 'admin' and user_id:
        query_pagos += " AND c.id_usuario = ?"
        params_pagos.append(user_id)

    if filter_user_id:
        query_pagos += " AND c.id_usuario = ?"
        params_pagos.append(filter_user_id)
        
    query_pagos += " GROUP BY c.id_contrato, r.mes_reportado"
    
    df_pagos = pd.read_sql_query(query_pagos, conn, params=params_pagos)
    
    conn.close()
    return df_contratos, df_pagos

def get_posiciones_dashboard(user_id=None, role='admin', year=None, filter_user_id=None):
    conn = get_connection()
    
    query = """
    SELECT 
        p.id_posicion,
        c.n_contrato,
        u.nombre as supervisor,
        p.numero,
        p.rpc,
        p.cdp,
        p.meta_area_funcional,
        p.proyecto_inv_producto,
        p.fondo,
        p.actividad,
        p.valor_posicion
    FROM posicion p
    JOIN contrato c ON p.id_contrato = c.id_contrato
    LEFT JOIN usuario u ON c.id_usuario = u.id_usuario
    WHERE c.borrado = 0 AND p.borrado = 0
    """
    
    params = []
    if role != 'admin' and user_id:
        query += " AND c.id_usuario = ?"
        params.append(user_id)

    if filter_user_id:
        query += " AND c.id_usuario = ?"
        params.append(filter_user_id)
        
    df_posiciones = pd.read_sql_query(query, conn, params=params)
    
    # Get payments
    query_pagos = """
    SELECT 
        r.id_posicion,
        r.mes_reportado,
        SUM(r.cantidad_reportada) as total_mes
    FROM reportes r
    JOIN posicion p ON r.id_posicion = p.id_posicion
    JOIN contrato c ON p.id_contrato = c.id_contrato
    WHERE r.borrado = 0
    """
    
    params_pagos = []
    if year:
        query_pagos += " AND r.año_reportado = ?"
        params_pagos.append(year)
        
    if role != 'admin' and user_id:
        query_pagos += " AND c.id_usuario = ?"
        params_pagos.append(user_id)

    if filter_user_id:
        query_pagos += " AND c.id_usuario = ?"
        params_pagos.append(filter_user_id)
        
    query_pagos += " GROUP BY r.id_posicion, r.mes_reportado"
    
    df_pagos = pd.read_sql_query(query_pagos, conn, params=params_pagos)
    
    conn.close()
    return df_posiciones, df_pagos

def get_posiciones_por_contrato(id_contrato):
    conn = get_connection()
    df = pd.read_sql_query("SELECT * FROM posicion WHERE id_contrato = ? AND borrado = 0", conn, params=(id_contrato,))
    conn.close()
    return df

def get_reportes_por_posicion(id_posicion):
    conn = get_connection()
    query = """
    SELECT r.*, u.nombre as creador
    FROM reportes r
    LEFT JOIN usuario u ON r.usuario_creador = u.id_usuario
    WHERE r.id_posicion = ? AND r.borrado = 0
    ORDER BY r.fecha_reporte DESC
    """
    df = pd.read_sql_query(query, conn, params=(id_posicion,))
    conn.close()
    return df

def get_full_history(start_date=None, end_date=None, user_id=None, contract_code=None, current_user_role=None, current_user_id=None):
    conn = get_connection()
    query = """
    SELECT 
        r.fecha_reporte as Fecha,
        u_creador.nombre as Usuario,
        'Reporte Pago' as Tipo,
        c.n_contrato as Contrato,
        p.numero as Posicion,
        r.cantidad_reportada as Valor,
        r.unidades as Unidades,
        r.cantidad as Cantidad,
        r.descripcion as Descripcion,
        r.borrado as Eliminado
    FROM reportes r
    JOIN posicion p ON r.id_posicion = p.id_posicion
    JOIN contrato c ON p.id_contrato = c.id_contrato
    LEFT JOIN usuario u_creador ON r.usuario_creador = u_creador.id_usuario
    WHERE 1=1
    """
    
    params = []
    
    if current_user_role != 'admin':
        query += " AND c.id_usuario = ?"
        params.append(current_user_id)

    if start_date:
        query += " AND date(r.fecha_reporte) >= date(?)"
        params.append(start_date)
    if end_date:
        query += " AND date(r.fecha_reporte) <= date(?)"
        params.append(end_date)
    if user_id: # Filter by specific user selected in filter
        query += " AND u_creador.id_usuario = ?"
        params.append(user_id)
    if contract_code:
        query += " AND c.n_contrato LIKE ?"
        params.append(f"%{contract_code}%")
        
    query += " ORDER BY r.fecha_reporte DESC"
    
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df

def get_contrato_by_n_contrato(n_contrato):
    conn = get_connection()
    c = conn.cursor()
    # Join with User and Provider to get names for comparison if needed
    query = """
    SELECT c.*, u.nombre as supervisor_nombre, p.nombre_rz as proveedor_nombre 
    FROM contrato c
    LEFT JOIN usuario u ON c.id_usuario = u.id_usuario
    LEFT JOIN proveedor p ON c.id_proveedor = p.id_proveedor
    WHERE c.n_contrato = ? AND c.borrado = 0
    """
    c.execute(query, (n_contrato,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_posicion_by_keys(id_contrato, numero, rpc=None):
    # Try to find by contract_id and number (assuming number is unique within contract)
    # If not, we might need to fallback to RPC, but let's stick to number as primary ID from excel
    conn = get_connection()
    c = conn.cursor()
    query = "SELECT * FROM posicion WHERE id_contrato = ? AND numero = ? AND borrado = 0"
    c.execute(query, (id_contrato, numero))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

# --- Update (Delete/Modify) ---
def update_posicion(id_posicion, vigencia, rpc, cdp, meta_area, proy_prod, fondo, cppet, entidad, actividad, valor, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        UPDATE posicion 
        SET vigencia=?, rpc=?, cdp=?, meta_area_funcional=?, proyecto_inv_producto=?, fondo=?, cppet=?, entidad=?, actividad=?, valor_posicion=?
        WHERE id_posicion=?
    ''', (vigencia, rpc, cdp, meta_area, proy_prod, fondo, cppet, entidad, actividad, valor, id_posicion))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "EDITAR", "posicion", f"Posicion ID {id_posicion} actualizada")
    return True

def delete_posicion(id_posicion, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    # Check for reports
    c.execute("SELECT COUNT(*) FROM reportes WHERE id_posicion = ? AND borrado = 0", (id_posicion,))
    if c.fetchone()[0] > 0:
        conn.close()
        return False, "No se puede borrar la posición porque tiene reportes activos."
        
    c.execute("UPDATE posicion SET borrado = 1 WHERE id_posicion = ?", (id_posicion,))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "BORRAR", "posicion", f"Posicion ID {id_posicion} borrada")
    return True, "Posición borrada."

def delete_reporte(id_reporte, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    fecha_actual = datetime.now()
    c.execute('''
        UPDATE reportes 
        SET borrado = 1, fecha_modificado = ?, usuario_modificador = ?
        WHERE id_reporte = ?
    ''', (fecha_actual, usuario_modificador, id_reporte))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "BORRAR", "reportes", f"Reporte ID {id_reporte} borrado")

# --- Audit ---
def log_auditoria(id_usuario, accion, tabla, detalle):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO auditoria (fecha, id_usuario, accion, tabla, detalle)
        VALUES (?, ?, ?, ?, ?)
    ''', (datetime.now(), id_usuario, accion, tabla, detalle))
    conn.commit()
    conn.close()

def get_audit_history(limit=500):
    conn = get_connection()
    query = """
    SELECT 
        a.fecha,
        u.nombre as usuario,
        a.accion,
        a.tabla,
        a.detalle
    FROM auditoria a
    LEFT JOIN usuario u ON a.id_usuario = u.id_usuario
    ORDER BY a.fecha DESC
    LIMIT ?
    """
    df = pd.read_sql_query(query, conn, params=(limit,))
    conn.close()
    return df

# --- Update & Delete (General) ---

# Usuarios
def update_usuario(id_usuario, nombre, cargo, rol, email, celular, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        UPDATE usuario 
        SET nombre=?, cargo=?, rol=?, email=?, celular=?
        WHERE id_usuario=?
    ''', (nombre, cargo, rol, email, celular, id_usuario))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "EDITAR", "usuario", f"Usuario ID {id_usuario} actualizado: {nombre}")
    return True

def delete_usuario(id_usuario, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE usuario SET borrado = 1 WHERE id_usuario = ?", (id_usuario,))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "BORRAR", "usuario", f"Usuario ID {id_usuario} borrado")
    return True

# Proveedores
def update_proveedor(id_proveedor, nombre_rz, cc_nit, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        UPDATE proveedor 
        SET nombre_rz=?, cc_nit=?
        WHERE id_proveedor=?
    ''', (nombre_rz, cc_nit, id_proveedor))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "EDITAR", "proveedor", f"Proveedor ID {id_proveedor} actualizado: {nombre_rz}")
    return True

def delete_proveedor(id_proveedor, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE proveedor SET borrado = 1 WHERE id_proveedor = ?", (id_proveedor,))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "BORRAR", "proveedor", f"Proveedor ID {id_proveedor} borrado")
    return True

# Contratos
def update_contrato(id_contrato, n_contrato, objeto, id_proveedor, id_usuario_sup, usuario_modificador):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        UPDATE contrato 
        SET n_contrato=?, objeto=?, id_proveedor=?, id_usuario=?
        WHERE id_contrato=?
    ''', (n_contrato, objeto, id_proveedor, id_usuario_sup, id_contrato))
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "EDITAR", "contrato", f"Contrato ID {id_contrato} ({n_contrato}) actualizado")
    return True

def delete_contrato(id_contrato, usuario_modificador):
    # Check dependencies (Reportes)
    conn = get_connection()
    c = conn.cursor()
    
    # Check active reports associated with positions of this contract
    c.execute("""
        SELECT COUNT(*) FROM reportes r
        JOIN posicion p ON r.id_posicion = p.id_posicion
        WHERE p.id_contrato = ? AND r.borrado = 0
    """, (id_contrato,))
    count = c.fetchone()[0]
    
    if count > 0:
        conn.close()
        return False, "No se puede borrar el contrato porque tiene reportes activos. Borre los reportes primero."
    
    # Soft delete positions
    c.execute("UPDATE posicion SET borrado = 1 WHERE id_contrato = ?", (id_contrato,))
    # Soft delete contract
    c.execute("UPDATE contrato SET borrado = 1 WHERE id_contrato = ?", (id_contrato,))
    
    conn.commit()
    conn.close()
    log_auditoria(usuario_modificador, "BORRAR", "contrato", f"Contrato ID {id_contrato} borrado (y sus posiciones)")
    return True, "Contrato borrado exitosamente."


# --- Helpers for Dropdowns ---
def get_distinct_values(table, column):
    conn = get_connection()
    c = conn.cursor()
    c.execute(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL AND {column} != ''")
    rows = c.fetchall()
    conn.close()
    return [row[0] for row in rows]

def get_posicion_options():
    conn = get_connection()
    c = conn.cursor()
    
    # Simple columns
    cols = ['rpc', 'cdp', 'fondo', 'cppet', 'entidad', 'actividad']
    options = {}
    for col in cols:
        c.execute(f"SELECT DISTINCT {col} FROM posicion WHERE {col} IS NOT NULL AND {col} != ''")
        options[col] = [row[0] for row in c.fetchall()]
        
    # Combined columns
    c.execute("SELECT DISTINCT meta_area_funcional FROM posicion WHERE meta_area_funcional IS NOT NULL")
    mafs = [row[0] for row in c.fetchall()]
    options['anio_meta'] = sorted(list(set(x.split('/')[0] for x in mafs if '/' in x)))
    options['meta'] = sorted(list(set(x.split('/')[1] for x in mafs if x.count('/') >= 1)))
    options['area'] = sorted(list(set(x.split('/')[2] for x in mafs if x.count('/') >= 2)))
    
    c.execute("SELECT DISTINCT proyecto_inv_producto FROM posicion WHERE proyecto_inv_producto IS NOT NULL")
    pips = [row[0] for row in c.fetchall()]
    options['anio_proy'] = sorted(list(set(x.split('/')[0] for x in pips if '/' in x)))
    options['proy'] = sorted(list(set(x.split('/')[1] for x in pips if x.count('/') >= 1)))
    options['prod'] = sorted(list(set(x.split('/')[2] for x in pips if x.count('/') >= 2)))
    
    conn.close()
    return options
