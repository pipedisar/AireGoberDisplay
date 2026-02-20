import streamlit as st
import pandas as pd
from datetime import datetime
import src.database_logic as db
import time
import difflib

# --- Config ---
st.set_page_config(
    page_title="AireContratos - Gobernación de Cundinamarca",
    page_icon="🏛️",
    layout="wide"
)

# --- Init ---
if 'db_initialized' not in st.session_state:
    db.init_db()
    st.session_state['db_initialized'] = True

if 'user' not in st.session_state:
    st.session_state['user'] = None

# --- Helper Functions ---
def normalize_text(text):
    if isinstance(text, str):
        return " ".join(text.split())
    return text

def similar(a, b):
    return difflib.SequenceMatcher(None, str(a).lower(), str(b).lower()).ratio()

def select_or_input(label, options, key, placeholder=""):
    selection = st.selectbox(label, options=[""] + sorted(options) + ["➕ Nuevo..."], key=f"sel_{key}", placeholder=placeholder)
    if selection == "➕ Nuevo...":
        return st.text_input(f"Digite {label}", key=f"txt_{key}")
    return selection

def login():
    st.title("🔐 Iniciar Sesión")
    username = st.text_input("Usuario")
    password = st.text_input("Contraseña", type="password")
    if st.button("Ingresar"):
        user = db.check_login(username, password)
        if user:
            st.session_state['user'] = {
                'id': user['id_usuario'],
                'nombre': user['nombre'],
                'rol': user['rol'],
                'username': user['nombre_usuario']
            }
            st.rerun()
        else:
            st.error("Usuario o contraseña incorrectos")

def logout():
    st.session_state['user'] = None
    st.rerun()

# --- Views ---
def view_mass_upload():
    st.header("📤 Carga Masiva de Datos")
    
    if 'upload_stage' not in st.session_state:
        st.session_state['upload_stage'] = 0
    if 'excel_data' not in st.session_state:
        st.session_state['excel_data'] = None
    if 'entity_mapping' not in st.session_state:
        st.session_state['entity_mapping'] = {'users': {}, 'providers': {}}
    
    # --- Stage 0: Upload ---
    if st.session_state['upload_stage'] == 0:
        st.info("Por favor cargue un archivo Excel (.xlsx) con las columnas requeridas.")
        uploaded_file = st.file_uploader("Seleccionar archivo Excel", type=['xlsx'])
        
        if uploaded_file:
            try:
                df = pd.read_excel(uploaded_file)
                # Normalize columns to compare easily
                df.columns = [c.strip() for c in df.columns]
                
                # Check required columns (Normalized list)
                required_cols = [
                    "Proveedor", "Supervisor", "N° concepto precontractual", 
                    "N° de contrato", "Objeto contractual", "Posición", 
                    "Vigencia", "Entidad", "Área funcional", "Producto", 
                    "Actividad", "Fondo", "CCPET", "Valor total", 
                    "CDP", "RPC"
                ]
                
                missing = [c for c in required_cols if c not in df.columns]
                
                if missing:
                    st.error(f"Faltan las siguientes columnas en el Excel: {', '.join(missing)}")
                    st.write("Columnas detectadas:", df.columns.tolist())
                else:
                    # Normalize Data content
                    for col in df.select_dtypes(include=['object']):
                        df[col] = df[col].apply(normalize_text)
                    
                    st.session_state['excel_data'] = df
                    st.success("Archivo cargado y estructura validada.")
                    if st.button("Continuar a Resolución de Entidades"):
                        st.session_state['upload_stage'] = 1
                        st.rerun()
            except Exception as e:
                st.error(f"Error al leer el archivo: {e}")

    # --- Stage 1: Entity Resolution ---
    elif st.session_state['upload_stage'] == 1:
                        st.subheader("Resolución de Entidades (Usuarios y Proveedores)")
                        df = st.session_state['excel_data']
                        
                        # 1. Supervisors (Users)
                        st.markdown("#### Supervisores")
                        unique_excel_users = df['Supervisor'].unique()
                        db_users = db.get_all_usuarios()
                        db_user_names = db_users['nombre'].tolist() if not db_users.empty else []
                        
                        col_u1, col_u2 = st.columns([1, 1])
                        
                        for u_excel in unique_excel_users:
                            if u_excel not in st.session_state['entity_mapping']['users']:
                                # Auto-match exact
                                if u_excel in db_user_names:
                                    st.session_state['entity_mapping']['users'][u_excel] = {'action': 'match', 'target': u_excel}
                                else:
                                    # Fuzzy
                                    best_match = None
                                    highest_score = 0
                                    for db_u in db_user_names:
                                        score = similar(u_excel, db_u)
                                        if score > highest_score:
                                            highest_score = score
                                            best_match = db_u
                                    
                                    if highest_score > 0.8:
                                        st.session_state['entity_mapping']['users'][u_excel] = {'action': 'fuzzy', 'target': best_match, 'score': highest_score}
                                    else:
                                        st.session_state['entity_mapping']['users'][u_excel] = {'action': 'new', 'target': u_excel}
                
                        # Render User Resolution UI
                        with st.container(border=True):
                            for u_excel, status in st.session_state['entity_mapping']['users'].items():
                                c1, c2, c3 = st.columns([2, 2, 2])
                                c1.write(f"Excel: **{u_excel}**")
                                
                                options = ["Crear Nuevo", f"Mapear a: {status.get('target', '')}"] if status['action'] == 'fuzzy' else ["Crear Nuevo"]
                                options.extend([f"Mapear a: {n}" for n in db_user_names])
                                
                                # Determine index
                                idx = 0
                                if status['action'] == 'match':
                                     idx = options.index(f"Mapear a: {status['target']}") if f"Mapear a: {status['target']}" in options else 0
                                elif status['action'] == 'fuzzy':
                                     idx = 1 # "Mapear a: target"
                                
                                choice = c2.selectbox(f"Acción para '{u_excel}'", options, index=idx, key=f"act_u_{u_excel}")
                                
                                if "Crear Nuevo" in choice:
                                     st.session_state['entity_mapping']['users'][u_excel]['final_action'] = 'create'
                                     c3.warning("Se creará usuario. (Faltarán datos)")
                                else:
                                     target = choice.split(": ")[1]
                                     st.session_state['entity_mapping']['users'][u_excel]['final_action'] = 'map'
                                     st.session_state['entity_mapping']['users'][u_excel]['final_target'] = target
                                     c3.success(f"Mapeado a ID existente")
                
                        # 2. Providers
                        st.markdown("#### Proveedores")
                        unique_excel_provs = df['Proveedor'].unique()
                        db_provs = db.get_all_proveedores()
                        db_prov_names = db_provs['nombre_rz'].tolist() if not db_provs.empty else []
                        
                        for p_excel in unique_excel_provs:
                            if p_excel not in st.session_state['entity_mapping']['providers']:
                                if p_excel in db_prov_names:
                                     st.session_state['entity_mapping']['providers'][p_excel] = {'action': 'match', 'target': p_excel}
                                else:
                                    best_match = None
                                    highest_score = 0
                                    for db_p in db_prov_names:
                                        score = similar(p_excel, db_p)
                                        if score > highest_score:
                                            highest_score = score
                                            best_match = db_p
                                    
                                    if highest_score > 0.8:
                                         st.session_state['entity_mapping']['providers'][p_excel] = {'action': 'fuzzy', 'target': best_match}
                                    else:
                                         st.session_state['entity_mapping']['providers'][p_excel] = {'action': 'new', 'target': p_excel}
                
                        # Render Provider UI
                        with st.container(border=True):
                             for p_excel, status in st.session_state['entity_mapping']['providers'].items():
                                c1, c2, c3 = st.columns([2, 2, 2])
                                c1.write(f"Excel: **{p_excel}**")
                                
                                options = ["Crear Nuevo", f"Mapear a: {status.get('target', '')}"] if status['action'] == 'fuzzy' else ["Crear Nuevo"]
                                options.extend([f"Mapear a: {n}" for n in db_prov_names])
                                
                                idx = 0
                                if status['action'] == 'match':
                                     idx = options.index(f"Mapear a: {status['target']}") if f"Mapear a: {status['target']}" in options else 0
                                elif status['action'] == 'fuzzy':
                                     idx = 1
                                
                                choice = c2.selectbox(f"Acción para '{p_excel}'", options, index=idx, key=f"act_p_{p_excel}")
                                
                                if "Crear Nuevo" in choice:
                                     st.session_state['entity_mapping']['providers'][p_excel]['final_action'] = 'create'
                                     c3.warning("Se creará proveedor. (NIT Pendiente)")
                                else:
                                     target = choice.split(": ")[1]
                                     st.session_state['entity_mapping']['providers'][p_excel]['final_action'] = 'map'
                                     st.session_state['entity_mapping']['providers'][p_excel]['final_target'] = target
                                     c3.success("Mapeado a existente")
        
    c_nav1, c_nav2 = st.columns(2)
    
    if c_nav1.button("⬅️ Atrás"):
        st.session_state['upload_stage'] = 0
        st.rerun()
    if c_nav2.button("Verificar Contratos y Posiciones ➡️"):
            st.session_state['upload_stage'] = 2
            st.rerun()

    # --- Stage 2: Integrity Check ---
    elif st.session_state['upload_stage'] == 2:
        st.subheader("Verificación de Contratos y Posiciones")
        df = st.session_state['excel_data']
        
        if 'conflicts' not in st.session_state:
            st.session_state['conflicts'] = []
            
            # Analyze Data
            conflicts = []
            
            # Group by Contract
            for n_contrato, group in df.groupby('N° de contrato'):
                existing_c = db.get_contrato_by_n_contrato(n_contrato)
                
                if existing_c:
                    # Check Contract Fields
                    excel_row = group.iloc[0]
                    
                    # Resolve IDs for comparison (Simulated)
                    u_map = st.session_state['entity_mapping']['users'][excel_row['Supervisor']]
                    p_map = st.session_state['entity_mapping']['providers'][excel_row['Proveedor']]
                    
                    target_u_name = u_map['final_target'] if u_map.get('final_action') == 'map' else excel_row['Supervisor']
                    target_p_name = p_map['final_target'] if p_map.get('final_action') == 'map' else excel_row['Proveedor']
                    
                    # Detect differences
                    diffs = []
                    if str(existing_c['objeto']) != str(excel_row['Objeto contractual']): diffs.append('Objeto')
                    if str(existing_c['concepto_pc']) != str(excel_row['N° concepto precontractual']): diffs.append('Concepto PC')
                    
                    if diffs:
                        conflicts.append({
                            'type': 'Contrato',
                            'key': n_contrato,
                            'diffs': diffs,
                            'action': 'update' # Default
                        })
                
                # Check Positions
                for idx, row in group.iterrows():
                    # Check if position exists
                    cid = existing_c['id_contrato'] if existing_c else None
                    if cid:
                        existing_p = db.get_posicion_by_keys(cid, row['Posición'])
                        if existing_p:
                            p_diffs = []
                            if float(existing_p['valor_posicion']) != float(row['Valor total']): p_diffs.append(f"Valor: {existing_p['valor_posicion']} vs {row['Valor total']}")
                            if normalize_text(existing_p['rpc']) != normalize_text(row['RPC']): p_diffs.append('RPC')
                            
                            if p_diffs:
                                conflicts.append({
                                    'type': 'Posición',
                                    'key': f"{n_contrato} - Pos {row['Posición']}",
                                    'diffs': p_diffs,
                                    'action': 'update',
                                    'raw_row_idx': idx
                                })

            st.session_state['conflicts'] = conflicts

        # Display Summary
        st.write(f"Total registros en Excel: {len(df)}")
        st.write(f"Conflictos detectados: {len(st.session_state['conflicts'])}")
        
        if st.session_state['conflicts']:
            st.warning("Se encontraron diferencias en registros existentes. Por favor revise:")
            for i, conf in enumerate(st.session_state['conflicts']):
                c1, c2, c3 = st.columns([2, 3, 2])
                c1.write(f"**{conf['type']}**: {conf['key']}")
                c2.write(f"Diferencias: {', '.join(conf['diffs'])}")
                act = c3.selectbox("Acción", ["Actualizar", "Ignorar (Mantener DB)"], key=f"conf_{i}")
                st.session_state['conflicts'][i]['action'] = 'update' if act == 'Actualizar' else 'ignore'
        else:
            st.success("Todo parece correcto. Los registros nuevos se crearán y los existentes idénticos se ignorarán.")

        c_nav1, c_nav2 = st.columns(2)
        if c_nav1.button("⬅️ Atrás"):
            st.session_state['upload_stage'] = 1
            st.rerun()
        
        if c_nav2.button("🚀 Ejecutar Carga Masiva"):
                            # EXECUTION
                            user_id = st.session_state['user']['id']
                            progress_bar = st.progress(0)
                            status_text = st.empty()
                            
                            # 1. Process Users & Providers
                            user_cache = {} 
                            prov_cache = {} 
                            
                            db_u = db.get_all_usuarios()
                            db_p = db.get_all_proveedores()
                            
                            for _, r in db_u.iterrows(): user_cache[r['nombre']] = r['id_usuario']
                            for _, r in db_p.iterrows(): prov_cache[r['nombre_rz']] = r['id_proveedor']
                            
                            for u_excel, settings in st.session_state['entity_mapping']['users'].items():
                                if settings.get('final_action') == 'map':
                                    user_cache[u_excel] = user_cache.get(settings['final_target'])
                                else:
                                     base_user = u_excel.lower().replace(" ", ".")
                                     if db.create_usuario(u_excel, "Supervisor (Importado)", base_user, "123456", "supervisor", "", ""):
                                         new_u = db.check_login(base_user, "123456")
                                         user_cache[u_excel] = new_u['id_usuario']
                            
                            for p_excel, settings in st.session_state['entity_mapping']['providers'].items():
                                if settings.get('final_action') == 'map':
                                    prov_cache[p_excel] = prov_cache.get(settings['final_target'])
                                else:
                                    if db.create_proveedor(p_excel, "PENDIENTE"):
                                        new_ps = db.get_all_proveedores()
                                        pid = new_ps[new_ps['nombre_rz'] == p_excel].iloc[0]['id_proveedor']
                                        prov_cache[p_excel] = pid
                
                            # 2. Process Contracts & Positions
                            total_rows = len(df)
                            contract_cache = {} 
                            
                            for idx, row in df.iterrows():
                                progress_bar.progress((idx + 1) / total_rows)
                                status_text.text(f"Procesando fila {idx+1}/{total_rows}...")
                                
                                uid = user_cache.get(row['Supervisor'])
                                pid = prov_cache.get(row['Proveedor'])
                                
                                if not uid or not pid:
                                    continue
                                
                                n_contrato = str(row['N° de contrato'])
                                
                                if n_contrato not in contract_cache:
                                    existing_c = db.get_contrato_by_n_contrato(n_contrato)
                                    if not existing_c:
                                        cid = db.create_contrato(pid, uid, row['N° concepto precontractual'], n_contrato, row['Objeto contractual'])
                                        contract_cache[n_contrato] = cid
                                    else:
                                        cid = existing_c['id_contrato']
                                        contract_cache[n_contrato] = cid
                                        conf = next((c for c in st.session_state['conflicts'] if c['key'] == n_contrato), None)
                                        if conf and conf['action'] == 'update':
                                            db.update_contrato(cid, n_contrato, row['Objeto contractual'], pid, uid, user_id)
                
                                cid = contract_cache[n_contrato]
                                pos_num = row['Posición']
                                existing_p = db.get_posicion_by_keys(cid, pos_num)
                                val_pos = row['Valor total']
                                
                                if not existing_p:
                                    db.create_posicion(
                                        cid, pos_num, row['Vigencia'], row['RPC'], row['CDP'], 
                                        row['Área funcional'], row['Producto'], row['Fondo'], 
                                        row['CCPET'], row['Entidad'], row['Actividad'], val_pos
                                    )
                                else:
                                    conf = next((c for c in st.session_state['conflicts'] if c['key'] == f"{n_contrato} - Pos {pos_num}"), None)
                                    if conf and conf['action'] == 'update':
                                        db.update_posicion(
                                            existing_p['id_posicion'], row['Vigencia'], row['RPC'], row['CDP'], 
                                            row['Área funcional'], row['Producto'], row['Fondo'], 
                                            row['CCPET'], row['Entidad'], row['Actividad'], val_pos, user_id
                                        )
                
                            st.success("¡Carga masiva completada exitosamente!")
                            time.sleep(2)
                            st.session_state.pop('upload_stage', None)
                            st.session_state.pop('excel_data', None)
                            st.rerun()


def view_dashboard():
    # Year Selection
    years = db.get_available_years()
    current_year = datetime.now().year
    if current_year not in years:
        years.append(current_year)
    years = sorted(list(set(years)), reverse=True)
    
    col_filter, col_title = st.columns([1, 3])
    with col_filter:
        selected_year = st.selectbox("Seleccionar Año", years, index=years.index(current_year) if current_year in years else 0)
    
    with col_title:
        c_img, c_txt = st.columns([1, 4])
        with c_img:
            st.image("img/logo_sec.png", width=100)
        with c_txt:
            st.header(f"📊 Dashboard - Año {selected_year}")
    
    user = st.session_state['user']
    
    # Filter for Admin
    filter_uid = None
    if user['rol'] == 'admin':
        all_users = db.get_all_usuarios()
        # Filter mostly supervisors/admins
        supervisors = sorted(all_users['nombre'].unique().tolist())
        sel_sup = st.selectbox("Filtrar por Supervisor (Admin)", ["Todos"] + supervisors)
        if sel_sup != "Todos":
             filter_uid = all_users[all_users['nombre'] == sel_sup].iloc[0]['id_usuario']

    df_contratos, df_pagos = db.get_contratos_dashboard(user['id'], user['rol'], year=selected_year, filter_user_id=filter_uid)
    
    if df_contratos.empty:
        st.info("No hay contratos registrados para mostrar con los filtros actuales.")
    else:
        # Process Data for Grid
        # Create pivot table for payments
        if not df_pagos.empty:
            pivot_pagos = df_pagos.pivot(index='id_contrato', columns='mes_reportado', values='total_mes').fillna(0)
        else:
            pivot_pagos = pd.DataFrame()

        # Months order
        months = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 
                  'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
        
        # Merge and Calculate
        rows = []
        for _, contrato in df_contratos.iterrows():
            cid = contrato['id_contrato']
            row = {
                'Código': contrato['n_contrato'],
                'Supervisor': contrato['supervisor'],
                'Valor Contrato': contrato['valor_total'],
            }
            
            total_pagado = 0
            if not pivot_pagos.empty and cid in pivot_pagos.index:
                for mes in months:
                    val = pivot_pagos.loc[cid].get(mes, 0)
                    row[mes] = val
                    total_pagado += val
            else:
                for mes in months:
                    row[mes] = 0.0
            
            row['Total Pagado'] = total_pagado
            row['Saldo Restante'] = contrato['valor_total'] - total_pagado
            rows.append(row)
        
        df_display = pd.DataFrame(rows)
        
        # Styling
        def highlight_negative(s):
            return ['color: red' if v < 0 else '' for v in s]

        st.dataframe(
            df_display.style.format({
                'Valor Contrato': '${:,.2f}',
                'Total Pagado': '${:,.2f}',
                'Saldo Restante': '${:,.2f}',
                **{m: '${:,.2f}' for m in months}
            }).applymap(lambda x: 'color: red;' if isinstance(x, (int, float)) and x < 0 else '', subset=['Saldo Restante']),
            use_container_width=True
        )

        # Download Button
        csv = df_display.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Descargar Tabla Pivotada (Contratos)",
            data=csv,
            file_name=f'dashboard_pivot_{selected_year}.csv',
            mime='text/csv',
        )
    
    # --- Detail View (Pivoted Positions) ---
    st.divider()
    st.subheader("🔍 Detalle de Posiciones (Pivotado)")
    
    df_pos_dash, df_pagos_pos = db.get_posiciones_dashboard(user['id'], user['rol'], year=selected_year, filter_user_id=filter_uid)
    
    if not df_pos_dash.empty:
        # Pivot payments
        pivot_pos = pd.DataFrame()
        if not df_pagos_pos.empty:
            pivot_pos = df_pagos_pos.pivot(index='id_posicion', columns='mes_reportado', values='total_mes').fillna(0)
            
        rows_pos = []
        months = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 
                  'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

        for _, pos in df_pos_dash.iterrows():
            pid = pos['id_posicion']
            valor_pos = pos['valor_posicion'] if pd.notnull(pos['valor_posicion']) else 0.0
            
            row = {
                'Contrato': pos['n_contrato'],
                'Numero Pos.':pos['numero'],
                'Supervisor': pos['supervisor'],
                'RPC': pos['rpc'],
                'CDP': pos['cdp'],
                'Valor Posición': valor_pos,
                'Meta/Area': pos['meta_area_funcional'],
                'Proyecto': pos['proyecto_inv_producto'],
                'Actividad': pos['actividad']
            }
            
            total_pagado = 0
            if not pivot_pos.empty and pid in pivot_pos.index:
                for mes in months:
                    val = pivot_pos.loc[pid].get(mes, 0)
                    row[mes] = val
                    total_pagado += val
            else:
                for mes in months:
                    row[mes] = 0.0
            
            row['Total Pagado'] = total_pagado
            row['Saldo Restante'] = valor_pos - total_pagado
            rows_pos.append(row)
            
        df_display_pos = pd.DataFrame(rows_pos)
        
        # Display
        st.dataframe(
            df_display_pos.style.format({
                'Valor Posición': '${:,.2f}',
                'Total Pagado': '${:,.2f}',
                'Saldo Restante': '${:,.2f}',
                **{m: '${:,.2f}' for m in months}
            }).applymap(lambda x: 'color: red;' if isinstance(x, (int, float)) and x < 0 else '', subset=['Saldo Restante']),
            use_container_width=True
        )
        
        # Download
        csv_pos = df_display_pos.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Descargar Tabla Posiciones Pivotada",
            data=csv_pos,
            file_name=f'posiciones_pivot_{selected_year}.csv',
            mime='text/csv',
        )
    else:
        st.info("No hay posiciones para mostrar con los filtros actuales.")


def view_users():
    st.header("👤 Gestión de Usuarios")
    
    with st.form("new_user_form"):
        col1, col2 = st.columns(2)
        with col1:
            nombre = st.text_input("Nombre Completo")
            cargo = st.text_input("Cargo")
            email = st.text_input("Email")
            rol = st.selectbox("Rol", ["admin", "supervisor", "solo_ver"])
        with col2:
            usuario = st.text_input("Nombre de Usuario")
            p1 = st.text_input("Contraseña", type="password")
            p2 = st.text_input("Confirmar Contraseña", type="password")
            celular = st.text_input("Celular")
            
        submitted = st.form_submit_button("Crear Usuario")
        
        if submitted:
            if p1 != p2:
                st.error("Las contraseñas no coinciden.")
            elif not nombre or not usuario or not p1:
                st.error("Faltan campos obligatorios.")
            else:
                if db.create_usuario(nombre, cargo, usuario, p1, rol, email, celular):
                    st.success("Usuario creado exitosamente.")
                else:
                    st.error("Error al crear usuario. El nombre de usuario ya existe.")

    st.divider()
    st.subheader("Usuarios Registrados")
    st.dataframe(db.get_all_usuarios())

def view_providers():
    st.header("🏢 Gestión de Proveedores")
    with st.form("new_provider_form"):
        col1, col2 = st.columns(2)
        nombre_rz = col1.text_input("Razón Social")
        cc_nit = col2.text_input("CC / NIT")
        
        if st.form_submit_button("Crear Proveedor"):
            if nombre_rz and cc_nit:
                if db.create_proveedor(nombre_rz, cc_nit):
                    st.success("Proveedor creado.")
                else:
                    st.error("Error: El CC/NIT ya existe.")
            else:
                st.error("Todos los campos son obligatorios.")
    
    st.divider()
    st.subheader("Proveedores Registrados")
    st.dataframe(db.get_all_proveedores())

def view_contracts():
    st.header("🗂️ Nuevo Contrato")
    
    # State for dynamic positions
    if 'temp_posiciones' not in st.session_state:
        st.session_state['temp_posiciones'] = []

    # Load options for positions
    pos_options = db.get_posicion_options()

    # 1. Contract Info
    st.subheader("Información General")
    
    # Load foreign keys
    proveedores = db.get_all_proveedores()
    usuarios = db.get_all_usuarios()
    
    if proveedores.empty or usuarios.empty:
        st.warning("Debe haber al menos un proveedor y un usuario registrados.")
        return

    col1, col2 = st.columns(2)
    with col1:
        n_contrato = st.text_input("No. Contrato")
        concepto_pc = st.text_input("Concepto Precontractual")
        # Valor total removed for contract, calculated by positions
    with col2:
        prov_opts = proveedores['nombre_rz'].tolist()
        prov_sel = st.selectbox("Proveedor", prov_opts)
        
        # Filter supervisors based on current user role
        if st.session_state['user']['rol'] == 'supervisor':
            sup_opts = [st.session_state['user']['nombre']]
        else:
            # Exclude solo_ver
            sup_opts = usuarios[usuarios['rol'] != 'solo_ver']['nombre'].tolist()
            
        sup_sel = st.selectbox("Supervisor", sup_opts)
    
    objeto = st.text_area("Objeto del Contrato")

    # 2. Positions Sub-menu
    st.divider()
    st.subheader("Posiciones Presupuestales")
    
    with st.expander("Añadir Nueva Posición", expanded=True):
        c1, c2, c3 = st.columns(3)
        vigencia = c1.number_input("Vigencia", value=datetime.now().year, step=1)
        rpc = select_or_input("RPC", pos_options['rpc'], "pos_rpc")
        cdp = select_or_input("CDP", pos_options['cdp'], "pos_cdp")
        
        with st.container(border=True):
            st.markdown("#####  Datos de Referencia")
            
            # Fila 1: Año / Meta / Área (Columnas proporcionales para mejor estética)
            c4_a, c4_b, c4_c = st.columns([1, 1, 2], gap="small")
            with c4_a:
                anio = select_or_input("Año Meta", pos_options['anio_meta'], "pos_anio_meta", placeholder="AAAA")
            with c4_b:
                meta = select_or_input("Meta", pos_options['meta'], "pos_meta", placeholder="Código")
            with c4_c:
                area = select_or_input("Área", pos_options['area'], "pos_area", placeholder="Nombre del Área")

            # Fila 2: Proyecto / Producto
            c5_a, c5_b, c5_c = st.columns(3, gap="small")
            with c5_a:
                anio_2 = select_or_input("Año Proyecto", pos_options['anio_proy'], "pos_anio_proy", placeholder="AAAA")
            with c5_b:
                proy = select_or_input("Proyecto de Inversión", pos_options['proy'], "pos_proy", placeholder="Cód. Proyecto")
            with c5_c:
                prod = select_or_input("Producto", pos_options['prod'], "pos_prod", placeholder="Cód. Producto")
            

        # Construcción de las variables finales
        meta_area_in = f'{anio}/{meta}/{area}'
        proy_prod_in = f'{anio_2}/{proy}/{prod}'
        
        c6, c7, c8, c9 = st.columns(4)
        fondo = select_or_input("Fondo", pos_options['fondo'], "pos_fondo")
        cppet = select_or_input("CPPET", pos_options['cppet'], "pos_cppet")
        entidad = select_or_input("Entidad", pos_options['entidad'], "pos_entidad")
        actividad = select_or_input("Actividad", pos_options['actividad'], "pos_actividad")
        
        c_val, _ = st.columns([1, 3])
        valor_pos = c_val.number_input("Valor Posición ($)", min_value=0.0, format="%.2f")
        
        if st.button("Agregar Posición a la Lista"):
            if not rpc or not cdp or not meta or not proy:
                st.error("Por favor complete los campos obligatorios de la posición (RPC, CDP, Meta, Proyecto).")
            else:
                st.session_state['temp_posiciones'].append({
                    'vigencia': vigencia, 'rpc': rpc, 'cdp': cdp,
                    'meta_area_funcional': meta_area_in,
                    'proyecto_inv_producto': proy_prod_in,
                    'fondo': fondo, 'cppet': cppet,
                    'entidad': entidad, 'actividad': actividad,
                    'valor': valor_pos
                })
                st.success("Posición agregada temporalmente.")

    # Show temp positions
    if st.session_state['temp_posiciones']:
        st.write("Posiciones a guardar:")
        df_temp = pd.DataFrame(st.session_state['temp_posiciones'])
        st.table(df_temp)
        
        total_contract = df_temp['valor'].sum()
        st.metric("Valor Total Estimado del Contrato", f"${total_contract:,.2f}")
        
        if st.button("Limpiar Lista de Posiciones"):
            st.session_state['temp_posiciones'] = []
            st.rerun()

    # 3. Final Save
    st.divider()
    if st.button("💾 Guardar Contrato Completo"):
        if not n_contrato or not st.session_state['temp_posiciones']:
            st.error("Debe llenar los datos del contrato y agregar al menos una posición.")
        else:
            # Get IDs
            pid = proveedores[proveedores['nombre_rz'] == prov_sel].iloc[0]['id_proveedor']
            uid = usuarios[usuarios['nombre'] == sup_sel].iloc[0]['id_usuario']
            
            cid = db.create_contrato(pid, uid, concepto_pc, n_contrato, objeto)
            if cid:
                # Save positions
                for i, pos in enumerate(st.session_state['temp_posiciones']):
                    db.create_posicion(
                        cid, i+1, pos['vigencia'], pos['rpc'], pos['cdp'],
                        pos['meta_area_funcional'], pos['proyecto_inv_producto'],
                        pos['fondo'], pos['cppet'], pos['entidad'], pos['actividad'], pos['valor']
                    )
                st.session_state['temp_posiciones'] = []
                st.success(f"Contrato {n_contrato} creado exitosamente con sus posiciones.")
                time.sleep(1)
                st.rerun()
            else:
                st.error("Error al crear contrato. Verifique si el número de contrato ya existe.")

def view_reports():
    st.header("💰 Reporte de Pagos")
    
    user = st.session_state['user']
    # Use the updated get_contratos_dashboard which filters correctly and returns more info
    df_contratos, _ = db.get_contratos_dashboard(user['id'], user['rol'])
    
    if df_contratos.empty:
        st.info("No tiene contratos asignados para reportar.")
        return

    # Select Contract
    contrato_sel = st.selectbox("Seleccione Contrato", df_contratos['n_contrato'])
    
    # Get contract details
    contrato_row = df_contratos[df_contratos['n_contrato'] == contrato_sel].iloc[0]
    contrato_id = contrato_row['id_contrato']
    
    # Display Contract Details
    with st.expander("ℹ️ Información del Contrato", expanded=True):
        c1, c2, c3 = st.columns(3)
        c1.metric("Proveedor", contrato_row['proveedor_nombre'] if contrato_row['proveedor_nombre'] else "N/A")
        c2.metric("Valor Total", f"${contrato_row['valor_total']:,.2f}")
        c3.text_area("Objeto del Contrato", contrato_row['objeto'], disabled=True, height=100)

    # Fetch Positions
    df_pos = db.get_posiciones_por_contrato(contrato_id)
    if df_pos.empty:
        st.error("Este contrato no tiene posiciones.")
        return
    
    # Position Summary Table
    st.subheader("📋 Resumen de Posiciones")
    df_summary = df_pos[['proyecto_inv_producto', 'actividad', 'fondo', 'meta_area_funcional', 'valor_posicion']].copy()
    df_summary.columns = ["Proyecto de Inversión / Producto", "Actividad", "Fondo", "Meta", "Valor"]
    st.dataframe(df_summary.style.format({'Valor': '${:,.2f}'}), use_container_width=True)

    st.divider()
    st.subheader("📝 Nuevo Reporte")
        
    # Select Position for Report
    df_pos['label'] = df_pos.apply(lambda x: f"Pos #{x['numero']} - {x['rpc']} - {x['actividad']} (${x['valor_posicion']:,.2f})", axis=1)
    pos_sel_label = st.selectbox("Seleccione Posición Presupuestal a Reportar", df_pos['label'])
    pos_id = df_pos[df_pos['label'] == pos_sel_label].iloc[0]['id_posicion']

    # Report Form
    with st.form("report_form"):
        c1, c2, c3 = st.columns(3)
        meses = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 
                 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
        mes = c1.selectbox("Mes", meses)
        anio = c2.number_input("Año", value=datetime.now().year, step=1)
        cantidad_monetaria = c3.number_input("Valor a Pagar ($)", min_value=0.0, format="%.2f")
        
        c4, c5 = st.columns(2)
        unidades = c4.selectbox("Unidades", ["Numero", "Kilómetro"])
        cantidad_fisica = c5.number_input("Cantidad (Física)", min_value=0.0, format="%.2f")
        
        descripcion = st.text_area("Descripción")
        
        if st.form_submit_button("Registrar Reporte"):
            if cantidad_monetaria >= 0:
                db.create_reporte(pos_id, user['id'], mes, anio, cantidad_monetaria, unidades, cantidad_fisica, descripcion)
                st.success("Pago registrado exitosamente.")
                time.sleep(1)
                st.rerun()
            else:
                st.error("La cantidad monetaria debe ser mayor o igual a 0.")

    # View/Delete Previous Reports for this Position
    st.subheader("Historial de Pagos (Posición Actual)")
    df_reps = db.get_reportes_por_posicion(pos_id)
    
    if not df_reps.empty:
        for index, row in df_reps.iterrows():
            with st.container(border=True):
                col1, col2, col3, col4, col5 = st.columns([2, 2, 2, 3, 1])
                col1.write(f"📅 {row['mes_reportado']} {row['año_reportado']}")
                col2.write(f"💰 ${row['cantidad_reportada']:,.2f}")
                col3.write(f"📦 {row.get('cantidad', 0)} {row.get('unidades', '')}")
                col4.write(f"📝 {row.get('descripcion', '')}")
                
                # Allow deletion if user has access to this view (Admin or Supervisor of contract)
                if col5.button("🗑️", key=f"del_{row['id_reporte']}"):
                    db.delete_reporte(row['id_reporte'], user['id'])
                    st.warning("Reporte eliminado.")
                    time.sleep(1)
                    st.rerun()
    else:
        st.info("No hay pagos reportados para esta posición.")

def view_edit_delete():
    st.header("🛠️ Gestión Avanzada (Borrar / Editar)")
    
    tab1, tab2, tab3, tab4 = st.tabs(["Contratos", "Pagos (Reportes)", "Usuarios", "Proveedores"])
    
    user_id = st.session_state['user']['id']
    
    # --- TAB 1: CONTRATOS ---
    with tab1:
        st.subheader("Modificar Contratos")
        contratos, _ = db.get_contratos_dashboard(role='admin')
        
        if contratos.empty:
            st.info("No hay contratos.")
        else:
            c_sel_label = st.selectbox("Seleccionar Contrato", contratos['n_contrato'], key="edit_c_sel")
            c_row = contratos[contratos['n_contrato'] == c_sel_label].iloc[0]
            
            with st.form("edit_contract_form"):
                st.write(f"Editando: {c_sel_label}")
                
                # Fields
                new_n_contrato = st.text_input("No. Contrato", value=c_row['n_contrato'])
                new_objeto = st.text_area("Objeto", value=c_row['objeto'])
                st.metric("Valor Total (Suma de Posiciones)", f"${c_row['valor_total']:,.2f}")
                
                # FKs
                provs = db.get_all_proveedores()
                usrs = db.get_all_usuarios()
                
                # Get current indices
                try:
                    curr_prov_idx = provs[provs['nombre_rz'] == c_row['proveedor_nombre']].index[0]
                except:
                    curr_prov_idx = 0
                
                try:
                    curr_sup_idx = usrs[usrs['nombre'] == c_row['supervisor']].index[0]
                except:
                    curr_sup_idx = 0
                
                new_prov = st.selectbox("Proveedor", provs['nombre_rz'], index=int(curr_prov_idx))
                # Supervisors only (exclude solo_ver if possible, but admin can assign anyone)
                new_sup = st.selectbox("Supervisor", usrs['nombre'], index=int(curr_sup_idx))
                
                c1, c2 = st.columns(2)
                update_btn = c1.form_submit_button("💾 Actualizar Contrato")
                
                if update_btn:
                    pid = provs[provs['nombre_rz'] == new_prov].iloc[0]['id_proveedor']
                    uid = usrs[usrs['nombre'] == new_sup].iloc[0]['id_usuario']
                    
                    db.update_contrato(c_row['id_contrato'], new_n_contrato, new_objeto, pid, uid, user_id)
                    st.success("Contrato actualizado.")
                    time.sleep(1)
                    st.rerun()

            # --- Manage Positions ---
            st.divider()
            st.subheader("Gestionar Posiciones Presupuestales")
            posiciones = db.get_posiciones_por_contrato(c_row['id_contrato'])

            if posiciones.empty:
                st.info("Este contrato no tiene posiciones activas.")
            else:
                for idx, pos in posiciones.iterrows():
                    with st.expander(f"Posición #{pos['numero']} - {pos['rpc']} (${pos['valor_posicion']:,.2f})"):
                        with st.form(f"edit_pos_form_{pos['id_posicion']}"):
                            c1, c2, c3 = st.columns(3)
                            p_vigencia = c1.number_input("Vigencia", value=pos['vigencia'])
                            p_rpc = c2.text_input("RPC", value=pos['rpc'])
                            p_cdp = c3.text_input("CDP", value=pos['cdp'])
                            
                            c4, c5 = st.columns(2)
                            p_meta = c4.text_input("Meta/Area (Año/Meta/Area)", value=pos['meta_area_funcional'])
                            p_proy = c5.text_input("Proyecto/Prod (Año/Proy/Prod)", value=pos['proyecto_inv_producto'])
                            
                            c6, c7, c8, c9 = st.columns(4)
                            p_fondo = c6.text_input("Fondo", value=pos['fondo'] if pos['fondo'] else "")
                            p_cppet = c7.text_input("CPPET", value=pos['cppet'] if pos['cppet'] else "")
                            p_entidad = c8.text_input("Entidad", value=pos['entidad'] if pos['entidad'] else "")
                            p_actividad = c9.text_input("Actividad", value=pos['actividad'] if pos['actividad'] else "")
                            
                            p_valor = st.number_input("Valor Posición ($)", min_value=0.0, value=pos['valor_posicion'] if pd.notnull(pos['valor_posicion']) else 0.0, format="%.2f")
                            
                            if st.form_submit_button("💾 Guardar Cambios Posición"):
                                db.update_posicion(pos['id_posicion'], p_vigencia, p_rpc, p_cdp, p_meta, p_proy, p_fondo, p_cppet, p_entidad, p_actividad, p_valor, user_id)
                                st.success("Posición actualizada.")
                                time.sleep(1)
                                st.rerun()

                        col_del, _ = st.columns([1, 4])
                        if col_del.button("🗑️ Borrar Posición", key=f"del_pos_{pos['id_posicion']}"):
                             success, msg = db.delete_posicion(pos['id_posicion'], user_id)
                             if success:
                                 st.success(msg)
                                 time.sleep(1)
                                 st.rerun()
                             else:
                                 st.error(msg)

            # Delete outside form to avoid nested form submission issues or accidental deletes
            st.divider()
            with st.expander("🗑️ Zona de Peligro - Borrar Contrato"):
                st.warning("Para borrar un contrato, primero debe eliminar todos sus reportes de pago.")
                if st.button("Borrar Contrato Definitivamente", key="del_contract_btn"):
                    success, msg = db.delete_contrato(c_row['id_contrato'], user_id)
                    if success:
                        st.success(msg)
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error(msg)

    # --- TAB 2: PAGOS ---
    with tab2:
        st.subheader("Buscar y Borrar Pagos")
        st.info("Para modificar un pago, debe borrarlo y crearlo nuevamente.")
        
        # Filters
        all_contratos = db.get_contratos_dashboard(role='admin')[0]
        if not all_contratos.empty:
            fil_c = st.selectbox("Filtrar por Contrato", ["Todos"] + all_contratos['n_contrato'].tolist())
            c_code = fil_c if fil_c != "Todos" else None
            
            # Re-use get_full_history to find payments
            # (Limiting to recent 100 or providing date range could be better, but let's show last 50 by default)
            st.write("Últimos 50 pagos registrados (según filtros):")
            
            # Since get_full_history returns a formatted DF, we might need a rawer query or just map it back.
            # But get_full_history joins heavily.
            # Let's make a custom search for this tab or use get_full_history and match by description/date?
            # Better: List payments for selected contract.
            
            if c_code:
                # Find contract ID
                cid = all_contratos[all_contratos['n_contrato'] == c_code].iloc[0]['id_contrato']
                # Get positions
                pos = db.get_posiciones_por_contrato(cid)
                if not pos.empty:
                    # Get all reports for these positions
                    all_reps = pd.DataFrame()
                    for _, p_row in pos.iterrows():
                        reps = db.get_reportes_por_posicion(p_row['id_posicion'])
                        if not reps.empty:
                            # Add Position info
                            reps['Posición'] = f"Pos #{p_row['numero']}"
                            all_reps = pd.concat([all_reps, reps])
                    
                    if not all_reps.empty:
                        all_reps = all_reps.sort_values('fecha_reporte', ascending=False)
                        
                        for idx, row in all_reps.iterrows():
                            with st.container(border=True):
                                c1, c2, c3, c4 = st.columns([2, 3, 3, 1])
                                c1.write(f"**{row['Posición']}**")
                                c2.write(f"{row['mes_reportado']} {row['año_reportado']} - ${row['cantidad_reportada']:,.2f}")
                                c3.write(row['descripcion'])
                                if c4.button("🗑️", key=f"del_rep_tab2_{row['id_reporte']}"):
                                    db.delete_reporte(row['id_reporte'], user_id)
                                    st.success("Pago eliminado.")
                                    time.sleep(1)
                                    st.rerun()
                    else:
                        st.info("No hay pagos para este contrato.")
                else:
                    st.warning("Este contrato no tiene posiciones.")
            else:
                st.write("Seleccione un contrato para ver sus pagos y gestionarlos.")
        else:
            st.warning("No hay contratos.")

    # --- TAB 3: USUARIOS ---
    with tab3:
        st.subheader("Modificar Usuarios")
        users = db.get_all_usuarios()
        
        if not users.empty:
            u_sel_name = st.selectbox("Seleccionar Usuario", users['nombre_usuario'])
            u_row = users[users['nombre_usuario'] == u_sel_name].iloc[0]
            
            with st.form("edit_user_form"):
                st.write(f"Editando: {u_row['nombre']}")
                
                nm = st.text_input("Nombre", value=u_row['nombre'])
                cg = st.text_input("Cargo", value=u_row['cargo'] if u_row['cargo'] else "")
                rl = st.selectbox("Rol", ["admin", "supervisor", "solo_ver"], index=["admin", "supervisor", "solo_ver"].index(u_row['rol']))
                em = st.text_input("Email", value=u_row['email'] if u_row['email'] else "")
                cl = st.text_input("Celular", value=u_row['celular'] if u_row['celular'] else "")
                
                if st.form_submit_button("Actualizar Usuario"):
                    db.update_usuario(u_row['id_usuario'], nm, cg, rl, em, cl, user_id)
                    st.success("Usuario actualizado.")
                    time.sleep(1)
                    st.rerun()
            
            st.divider()
            if u_row['nombre_usuario'] != 'admin': # Prevent deleting main admin if possible, or just be careful
                if st.button("Borrar Usuario", key="del_user_btn"):
                    db.delete_usuario(u_row['id_usuario'], user_id)
                    st.success(f"Usuario {u_row['nombre']} borrado.")
                    time.sleep(1)
                    st.rerun()
            else:
                st.info("No se puede borrar el usuario 'admin' principal por seguridad.")

    # --- TAB 4: PROVEEDORES ---
    with tab4:
        st.subheader("Modificar Proveedores")
        provs = db.get_all_proveedores()
        
        if not provs.empty:
            p_sel = st.selectbox("Seleccionar Proveedor", provs['nombre_rz'])
            p_row = provs[provs['nombre_rz'] == p_sel].iloc[0]
            
            with st.form("edit_prov_form"):
                nrz = st.text_input("Razón Social", value=p_row['nombre_rz'])
                nit = st.text_input("CC / NIT", value=p_row['cc_nit'])
                
                if st.form_submit_button("Actualizar Proveedor"):
                    db.update_proveedor(p_row['id_proveedor'], nrz, nit, user_id)
                    st.success("Proveedor actualizado.")
                    time.sleep(1)
                    st.rerun()
            
            st.divider()
            if st.button("Borrar Proveedor", key="del_prov_btn"):
                db.delete_proveedor(p_row['id_proveedor'], user_id)
                st.success(f"Proveedor {nrz} borrado.")
                time.sleep(1)
                st.rerun()


def view_history():
    st.header("📜 Historial Completo")
    
    tab_hist, tab_audit = st.tabs(["Reportes de Pago", "Auditoría del Sistema"])
    
    with tab_hist:
        # Filters
        c1, c2, c3, c4 = st.columns(4)
        start_date = c1.date_input("Desde", value=None)
        end_date = c2.date_input("Hasta", value=None)
        
        # User Filter
        all_users = db.get_all_usuarios()
        user_opts = ["Todos"] + all_users['nombre'].tolist()
        user_filter = c3.selectbox("Usuario", user_opts)
        
        contract_filter = c4.text_input("Buscar Contrato (Código)")
        
        # Resolve User ID for filter
        filter_uid = None
        if user_filter != "Todos":
            try:
                filter_uid = all_users[all_users['nombre'] == user_filter].iloc[0]['id_usuario']
            except:
                pass
        
        # Fetch Data
        user = st.session_state['user']
        df_hist = db.get_full_history(
            start_date, end_date, filter_uid, contract_filter, 
            user['rol'], user['id']
        )
        
        st.dataframe(df_hist, use_container_width=True)

    with tab_audit:
        st.subheader("Registro de Cambios (Admin)")
        if st.session_state['user']['rol'] == 'admin':
            df_audit = db.get_audit_history()
            st.dataframe(df_audit, use_container_width=True)
        else:
            st.warning("Solo los administradores pueden ver la auditoría del sistema.")


# --- Main Logic ---

if st.session_state['user'] is None:
    login()
else:
    # Sidebar
    st.sidebar.title(f"Hola, {st.session_state['user']['nombre']}")
    st.sidebar.caption(f"Rol: {st.session_state['user']['rol']}")
    
    menu_options = ["Dashboard", "Historial"]
    
    if st.session_state['user']['rol'] != 'solo_ver':
        menu_options.append("Reportar Pagos")
        
    if st.session_state['user']['rol'] in ['admin', 'supervisor']:
        menu_options.append("Gestión Contratos") # Create Contract
        
    if st.session_state['user']['rol'] == 'admin':
        menu_options.extend(["Gestión Usuarios", "Gestión Proveedores", "Borrar / Editar", "Carga Masiva"])
        
    selection = st.sidebar.radio("Navegación", menu_options)
    
    if st.sidebar.button("Cerrar Sesión"):
        logout()

    # Router
    if selection == "Dashboard":
        view_dashboard()
    elif selection == "Gestión Usuarios":
        view_users()
    elif selection == "Gestión Proveedores":
        view_providers()
    elif selection == "Gestión Contratos":
        view_contracts()
    elif selection == "Reportar Pagos":
        view_reports()
    elif selection == "Historial":
        view_history()
    elif selection == "Borrar / Editar":
        view_edit_delete()
    elif selection == "Carga Masiva":
        view_mass_upload()
