"""
Módulo de conexión y coordinación documental con MongoDB (MongoDB Atlas GCP / Local).
Sistema de Gestión Clínica (Equipo 01) — Regla R5 (Arquitectura Híbrida PG + MongoDB).

Colecciones clínicas flexibles administradas:
  1. cuestionarios_instrumentos  -> plantillas dinámicas y respuestas de instrumentos psicométricos
  2. bitacoras_emocionales       -> registros emocionales longitudinales del paciente
  3. resumenes_sesion_soap       -> transcripciones, notas SOAP y resúmenes automáticos simulados
  4. historial_ediciones_clinicas -> trazabilidad de versiones y notas clínicas extensas del terapeuta

Importante: Toda operación sobre PostgreSQL dentro de este módulo respeta R1
(exclusivamente vía CALL a Stored Procedures).
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
import certifi
from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

load_dotenv()

COLECCION_CUESTIONARIOS = "cuestionarios_instrumentos"
COLECCION_BITACORAS = "bitacoras_emocionales"
COLECCION_RESUMENES = "resumenes_sesion_soap"
COLECCION_HISTORIAL = "historial_ediciones_clinicas"

COLECCIONES_REQUERIDAS = (
    COLECCION_CUESTIONARIOS,
    COLECCION_BITACORAS,
    COLECCION_RESUMENES,
    COLECCION_HISTORIAL,
)

# Catálogo oficial de plantillas dinámicas para los 10 instrumentos psicométricos simulados
PLANTILLAS_INSTRUMENTOS: List[Dict[str, Any]] = [
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 1,
        "codigo": "PHQ-9",
        "nombre": "PHQ-9 (Depresión)",
        "version": "v1.0",
        "descripcion": "Cuestionario psicométrico simulado de seguimiento longitudinal (0 a 3 por ítem).",
        "escala": {
            "min": 0,
            "max": 3,
            "etiquetas": ["0 - Ningún día", "1 - Varios días", "2 - Más de la mitad de los días", "3 - Casi todos los días"],
        },
        "umbrales": {"leve": 5, "moderado": 10, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "P1", "texto": "Poco interés o placer en hacer actividades cotidianas", "id_dimension_pg": 2, "tipo": "likert"},
            {"codigo": "P2", "texto": "Sentirse decaído(a), deprimido(a) o sin esperanza", "id_dimension_pg": 1, "tipo": "likert"},
            {"codigo": "P3", "texto": "Dificultad para conciliar o mantener el sueño, o dormir demasiado", "id_dimension_pg": 3, "tipo": "likert"},
            {"codigo": "P4", "texto": "Sentirse cansado(a) o con poca energía", "id_dimension_pg": 2, "tipo": "likert"},
            {"codigo": "P5", "texto": "Falta de apetito o comer en exceso", "id_dimension_pg": 1, "tipo": "likert"},
            {"codigo": "P6", "texto": "Dificultad para concentrarse en lectura o trabajo", "id_dimension_pg": 1, "tipo": "likert"},
            {"codigo": "P7", "texto": "Comentario abierto: ¿Qué situación influyó más en tu ánimo esta quincena?", "id_dimension_pg": 1, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 2,
        "codigo": "GAD-7",
        "nombre": "GAD-7 (Ansiedad)",
        "version": "v1.0",
        "descripcion": "Escala simulada de ansiedad generalizada con subescalas cognitiva y somática.",
        "escala": {
            "min": 0,
            "max": 3,
            "etiquetas": ["0 - Nunca", "1 - Varios días", "2 - Más de la mitad de los días", "3 - Casi todos los días"],
        },
        "umbrales": {"leve": 5, "moderado": 10, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "G1", "texto": "Sentirse nervioso(a), ansioso(a) o con los nervios de punta", "id_dimension_pg": 4, "tipo": "likert"},
            {"codigo": "G2", "texto": "No poder dejar de preocuparse o controlar la preocupación", "id_dimension_pg": 4, "tipo": "likert"},
            {"codigo": "G3", "texto": "Preocuparse demasiado por diferentes cosas", "id_dimension_pg": 4, "tipo": "likert"},
            {"codigo": "G4", "texto": "Dificultad para relajarse físicamente", "id_dimension_pg": 5, "tipo": "likert"},
            {"codigo": "G5", "texto": "Estar tan inquieto(a) que es difícil permanecer sentado(a)", "id_dimension_pg": 5, "tipo": "likert"},
            {"codigo": "G6", "texto": "Comentario abierto: Describe los principales detonantes de ansiedad recientes", "id_dimension_pg": 4, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 3,
        "codigo": "PSS-10",
        "nombre": "PSS-10 (Estrés Percibido)",
        "version": "v1.0",
        "descripcion": "Evaluación simulada de sobrecarga emocional y afrontamiento percibido.",
        "escala": {
            "min": 0,
            "max": 4,
            "etiquetas": ["0 - Nunca", "1 - Casi nunca", "2 - De vez en cuando", "3 - A menudo", "4 - Muy a menudo"],
        },
        "umbrales": {"leve": 10, "moderado": 15, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "S1", "texto": "Afectación por situaciones inesperadas durante la semana", "id_dimension_pg": 6, "tipo": "likert"},
            {"codigo": "S2", "texto": "Sensación de no poder controlar aspectos importantes del día a día", "id_dimension_pg": 7, "tipo": "likert"},
            {"codigo": "S3", "texto": "Sensación de nerviosismo y estrés constante", "id_dimension_pg": 6, "tipo": "likert"},
            {"codigo": "S4", "texto": "Confianza para manejar problemas personales satisfactoriamente", "id_dimension_pg": 8, "tipo": "likert"},
            {"codigo": "S5", "texto": "Comentario abierto: ¿Qué estrategia te ayudó a disminuir el estrés?", "id_dimension_pg": 8, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 4,
        "codigo": "WHO-5",
        "nombre": "WHO-5 (Bienestar)",
        "version": "v1.0",
        "descripcion": "Índice simulado de bienestar positivo, vitalidad y calidad de descanso.",
        "escala": {
            "min": 0,
            "max": 5,
            "etiquetas": ["0 - Nunca", "1 - Poco tiempo", "2 - Menos de la mitad", "3 - Más de la mitad", "4 - La mayor parte", "5 - Todo el tiempo"],
        },
        "umbrales": {"bajo": 10, "optimo": 18, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "W1", "texto": "Me he sentido alegre y de buen ánimo", "id_dimension_pg": 9, "tipo": "likert"},
            {"codigo": "W2", "texto": "Me he sentido tranquilo(a) y relajado(a)", "id_dimension_pg": 9, "tipo": "likert"},
            {"codigo": "W3", "texto": "Me he sentido activo(a) y con energía", "id_dimension_pg": 9, "tipo": "likert"},
            {"codigo": "W4", "texto": "Me he despertado sintiéndome fresco(a) y descansado(a)", "id_dimension_pg": 10, "tipo": "likert"},
            {"codigo": "W5", "texto": "Comentario abierto: ¿Qué momento positivo destacas de esta semana?", "id_dimension_pg": 9, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 5,
        "codigo": "BDI-II",
        "nombre": "BDI-II (Depresión Cognitiva)",
        "version": "v1.0",
        "descripcion": "Inventario simulado de distorsiones cognitivas y estado de ánimo (0 a 3 por ítem).",
        "escala": {"min": 0, "max": 3, "etiquetas": ["0 - Ausente", "1 - Leve", "2 - Moderado", "3 - Intenso"]},
        "umbrales": {"leve": 5, "moderado": 10, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "B1", "texto": "Sensación de pesimismo respecto al futuro inmediato", "id_dimension_pg": 11, "tipo": "likert"},
            {"codigo": "B2", "texto": "Autocrítica excesiva ante errores cotidianos", "id_dimension_pg": 11, "tipo": "likert"},
            {"codigo": "B3", "texto": "Dificultad para tomar decisiones sencillas", "id_dimension_pg": 11, "tipo": "likert"},
            {"codigo": "B4", "texto": "Comentario abierto: ¿Qué pensamiento automático apareció con mayor frecuencia?", "id_dimension_pg": 11, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 6,
        "codigo": "BAI",
        "nombre": "BAI (Inventario de Ansiedad)",
        "version": "v1.0",
        "descripcion": "Escala simulada de activación fisiológica y síntomas somáticos de ansiedad.",
        "escala": {"min": 0, "max": 3, "etiquetas": ["0 - Nada", "1 - Levemente", "2 - Moderadamente", "3 - Severamente"]},
        "umbrales": {"leve": 5, "moderado": 10, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "A1", "texto": "Sensación de tensión muscular o temblor en manos", "id_dimension_pg": 12, "tipo": "likert"},
            {"codigo": "A2", "texto": "Palpitaciones o respiración acelerada en momentos de presión", "id_dimension_pg": 12, "tipo": "likert"},
            {"codigo": "A3", "texto": "Dificultad para relajar el cuerpo al final del día", "id_dimension_pg": 12, "tipo": "likert"},
            {"codigo": "A4", "texto": "Comentario abierto: ¿En qué situaciones físicas notaste mayor activación?", "id_dimension_pg": 12, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 7,
        "codigo": "ISI",
        "nombre": "ISI (Severidad de Insomnio)",
        "version": "v1.0",
        "descripcion": "Evaluación simulada de latencia, mantenimiento y calidad subjetiva del sueño.",
        "escala": {"min": 0, "max": 4, "etiquetas": ["0 - Ninguna", "1 - Leve", "2 - Moderada", "3 - Grave", "4 - Muy grave"]},
        "umbrales": {"leve": 7, "moderado": 12, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "I1", "texto": "Dificultad para conciliar el sueño al acostarse", "id_dimension_pg": 13, "tipo": "likert"},
            {"codigo": "I2", "texto": "Despertares nocturnos o despertar demasiado temprano", "id_dimension_pg": 13, "tipo": "likert"},
            {"codigo": "I3", "texto": "Interferencia del mal descanso en el desempeño diurno", "id_dimension_pg": 13, "tipo": "likert"},
            {"codigo": "I4", "texto": "Comentario abierto: Describe tu rutina habitual 60 minutos antes de dormir", "id_dimension_pg": 13, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 8,
        "codigo": "DASS-21",
        "nombre": "DASS-21 (Tensión Emocional)",
        "version": "v1.0",
        "descripcion": "Escala breve simulada de estrés reactivo, irritabilidad y sobrecarga afectiva.",
        "escala": {"min": 0, "max": 3, "etiquetas": ["0 - No me aplicó", "1 - A veces", "2 - Frecuentemente", "3 - Casi siempre"]},
        "umbrales": {"leve": 6, "moderado": 11, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "D1", "texto": "Tendencia a reaccionar con irritabilidad ante contratiempos menores", "id_dimension_pg": 14, "tipo": "likert"},
            {"codigo": "D2", "texto": "Sensación de estar sobrepasado(a) por demandas simultáneas", "id_dimension_pg": 14, "tipo": "likert"},
            {"codigo": "D3", "texto": "Impaciencia cuando se interrumpen mis actividades", "id_dimension_pg": 14, "tipo": "likert"},
            {"codigo": "D4", "texto": "Comentario abierto: ¿Qué pausa o límite ayudó a disminuir la tensión?", "id_dimension_pg": 14, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 9,
        "codigo": "ROSENBERG",
        "nombre": "Rosenberg (Autoestima Clínica)",
        "version": "v1.0",
        "descripcion": "Escala simulada de autovaloración personal y diálogo interno compasivo.",
        "escala": {"min": 0, "max": 3, "etiquetas": ["0 - Muy en desacuerdo", "1 - En desacuerdo", "2 - De acuerdo", "3 - Muy de acuerdo"]},
        "umbrales": {"leve": 6, "moderado": 11, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "R1", "texto": "Reconozco mis avances y cualidades de manera realista", "id_dimension_pg": 15, "tipo": "likert"},
            {"codigo": "R2", "texto": "Me trato con respeto incluso cuando cometo errores", "id_dimension_pg": 15, "tipo": "likert"},
            {"codigo": "R3", "texto": "Me siento capaz de afrontar retos cotidianos con apoyo adecuado", "id_dimension_pg": 15, "tipo": "likert"},
            {"codigo": "R4", "texto": "Comentario abierto: Menciona un logro personal reciente del que te sientas orgulloso(a)", "id_dimension_pg": 15, "tipo": "abierta"},
        ],
    },
    {
        "tipo_documento": "plantilla",
        "id_instrumento_pg": 10,
        "codigo": "MBI-SS",
        "nombre": "MBI-SS (Agotamiento)",
        "version": "v1.0",
        "descripcion": "Evaluación simulada de desgaste emocional, fatiga y eficacia percibida.",
        "escala": {"min": 0, "max": 4, "etiquetas": ["0 - Nunca", "1 - Raramente", "2 - A veces", "3 - Frecuentemente", "4 - Siempre"]},
        "umbrales": {"leve": 7, "moderado": 12, "alerta_clinica": 15},
        "preguntas": [
            {"codigo": "M1", "texto": "Sensación de agotamiento emocional al finalizar la jornada", "id_dimension_pg": 16, "tipo": "likert"},
            {"codigo": "M2", "texto": "Cansancio al pensar en las actividades pendientes del día siguiente", "id_dimension_pg": 16, "tipo": "likert"},
            {"codigo": "M3", "texto": "Dificultad para mantener motivación sostenida durante la semana", "id_dimension_pg": 16, "tipo": "likert"},
            {"codigo": "M4", "texto": "Comentario abierto: ¿Qué actividad de descanso te recargó mejor esta semana?", "id_dimension_pg": 16, "tipo": "abierta"},
        ],
    },
]

_PLANTILLAS_POR_ID: Dict[int, Dict[str, Any]] = {
    int(p["id_instrumento_pg"]): p for p in PLANTILLAS_INSTRUMENTOS
}

_cliente_mongo: Optional[MongoClient] = None


def obtener_cliente_mongo() -> MongoClient:
    """Devuelve un cliente MongoDB reutilizable configurado desde variables de entorno."""
    global _cliente_mongo
    if _cliente_mongo is None:
        uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
        kwargs: Dict[str, Any] = {
            "serverSelectionTimeoutMS": 5000,
            "connectTimeoutMS": 5000,
        }
        if uri.startswith("mongodb+srv://") or "tls=true" in uri.lower() or "ssl=true" in uri.lower():
            kwargs["tlsCAFile"] = certifi.where()
        _cliente_mongo = MongoClient(uri, **kwargs)
    return _cliente_mongo


def reiniciar_cliente_mongo() -> None:
    """Cierra y limpia el cliente cacheado (útil si cambia MONGO_URI en pruebas o recarga)."""
    global _cliente_mongo
    if _cliente_mongo is not None:
        _cliente_mongo.close()
        _cliente_mongo = None


def obtener_bd_mongo() -> Database:
    """Obtiene la instancia de base de datos documental configurada en MONGO_DB_NAME."""
    db_name = os.environ.get("MONGO_DB_NAME", "clinica_salud_mental")
    return obtener_cliente_mongo()[db_name]


def asegurar_indices_mongo() -> None:
    """Crea índices óptimos e idempotentes sobre las 4 colecciones clínicas."""
    db = obtener_bd_mongo()
    db[COLECCION_CUESTIONARIOS].create_index(
        [("tipo_documento", ASCENDING), ("id_instrumento_pg", ASCENDING)]
    )
    db[COLECCION_CUESTIONARIOS].create_index([("id_aplicacion_pg", ASCENDING)])
    db[COLECCION_CUESTIONARIOS].create_index(
        [("id_paciente_pg", ASCENDING), ("fecha_respuesta", DESCENDING)]
    )

    db[COLECCION_BITACORAS].create_index(
        [("id_paciente_pg", ASCENDING), ("fecha_registro", DESCENDING)]
    )

    db[COLECCION_RESUMENES].create_index(
        [("id_sesion_pg", ASCENDING)], unique=True
    )
    db[COLECCION_RESUMENES].create_index(
        [("id_terapeuta_pg", ASCENDING), ("fecha_sesion", DESCENDING)]
    )
    db[COLECCION_RESUMENES].create_index(
        [("id_paciente_pg", ASCENDING), ("fecha_sesion", DESCENDING)]
    )

    db[COLECCION_HISTORIAL].create_index(
        [("id_documento_origen", ASCENDING), ("version", DESCENDING)]
    )
    db[COLECCION_HISTORIAL].create_index([("id_sesion_pg", ASCENDING)])


def verificar_conexion_mongo() -> Tuple[bool, str, Dict[str, int]]:
    """Comprueba la conectividad real con MongoDB mediante comando ping y cuenta documentos."""
    try:
        db = obtener_bd_mongo()
        db.command("ping")
        conteos = {col: db[col].count_documents({}) for col in COLECCIONES_REQUERIDAS}
        return True, f"Conexión verificada con MongoDB ({db.name}).", conteos
    except Exception as exc:
        return False, f"No se pudo conectar a MongoDB: {exc}", {}


# ==============================================================================
# Operaciones Coordinadas PostgreSQL <-> MongoDB (con compensación ante error)
# ==============================================================================
def guardar_bitacora_coordinada(
    conn_pg: Any,
    id_paciente: int,
    datos_bitacora: Dict[str, Any],
) -> Tuple[Optional[str], Optional[int], str]:
    """
    Inserta una entrada emocional en MongoDB (`bitacoras_emocionales`) y registra
    su referencia (`id_documento_mongo`) en PostgreSQL vía `sp_registrar_referencia_bitacora`.
    Si falla PostgreSQL, compensa eliminando el documento recién creado en MongoDB.
    """
    db = obtener_bd_mongo()
    doc = {
        "id_paciente_pg": int(id_paciente),
        "fecha_registro": datos_bitacora.get("fecha_registro") or datetime.now(timezone.utc),
        "estado_animo": datos_bitacora.get("estado_animo", "Neutral"),
        "intensidad": int(datos_bitacora.get("intensidad", 5)),
        "energia": int(datos_bitacora.get("energia", 5)),
        "sueno_horas": float(datos_bitacora.get("sueno_horas", 7.0)),
        "detonantes": list(datos_bitacora.get("detonantes") or []),
        "pensamientos": (datos_bitacora.get("pensamientos") or "").strip(),
        "estrategias_usadas": list(datos_bitacora.get("estrategias_usadas") or []),
        "notas_libres": (datos_bitacora.get("notas_libres") or "").strip(),
        "etiquetas": list(datos_bitacora.get("etiquetas") or []),
    }

    res_insert = db[COLECCION_BITACORAS].insert_one(doc)
    mongo_id = str(res_insert.inserted_id)

    try:
        with conn_pg.cursor() as cur:
            cur.execute(
                "CALL sp_registrar_referencia_bitacora(%s, %s, NULL, NULL)",
                (int(id_paciente), mongo_id),
            )
            id_ref, msg = cur.fetchone()
        if id_ref is None:
            conn_pg.rollback()
            db[COLECCION_BITACORAS].delete_one({"_id": res_insert.inserted_id})
            return None, None, msg or "Error al registrar referencia en PostgreSQL; documento compensado."
        conn_pg.commit()
        return mongo_id, id_ref, msg
    except Exception as exc:
        conn_pg.rollback()
        db[COLECCION_BITACORAS].delete_one({"_id": res_insert.inserted_id})
        return None, None, f"Fallo coordinado PG-MongoDB (compensado): {exc}"


def guardar_resumen_soap_coordinado(
    conn_pg: Any,
    id_sesion: int,
    id_paciente: int,
    id_terapeuta: int,
    fecha_sesion: str,
    transcripcion_texto: str,
    nota_soap: Dict[str, str],
    resumen_automatico: str,
    palabras_clave: Optional[List[str]] = None,
    nota_extensa_terapeuta: str = "",
    editado_por_usuario_pg: Optional[int] = None,
    motivo_cambio: str = "Registro inicial de consulta",
) -> Tuple[Optional[str], Optional[int], str]:
    """
    Crea o actualiza un documento en `resumenes_sesion_soap`, registra la versión
    en `historial_ediciones_clinicas` y coordina `referencia_resumen` en PostgreSQL
    vía `sp_registrar_referencia_resumen` (con compensación en caso de fallo).
    """
    db = obtener_bd_mongo()
    ahora = datetime.now(timezone.utc)
    existente = db[COLECCION_RESUMENES].find_one({"id_sesion_pg": int(id_sesion)})

    if existente:
        nueva_version = int(existente.get("version_actual", 1)) + 1
        doc_previo = {
            "transcripcion_texto": existente.get("transcripcion_texto", ""),
            "nota_soap": existente.get("nota_soap"),
            "resumen_automatico_simulado": existente.get("resumen_automatico_simulado", ""),
            "palabras_clave": list(existente.get("palabras_clave") or []),
            "version_actual": existente.get("version_actual", 1),
            "actualizado_en": existente.get("actualizado_en", ahora),
        }
        snapshot_previo = {
            "nota_soap": existente.get("nota_soap"),
            "resumen_automatico_simulado": existente.get("resumen_automatico_simulado"),
            "version": existente.get("version_actual", 1),
        }
        mongo_oid = existente["_id"]
        mongo_id = str(mongo_oid)

        db[COLECCION_RESUMENES].update_one(
            {"_id": mongo_oid},
            {
                "$set": {
                    "transcripcion_texto": transcripcion_texto,
                    "nota_soap": nota_soap,
                    "resumen_automatico_simulado": resumen_automatico,
                    "palabras_clave": list(palabras_clave or []),
                    "version_actual": nueva_version,
                    "actualizado_en": ahora,
                }
            },
        )
        fue_nuevo = False
    else:
        nueva_version = 1
        doc_previo = None
        snapshot_previo = None
        doc_nuevo = {
            "id_sesion_pg": int(id_sesion),
            "id_paciente_pg": int(id_paciente),
            "id_terapeuta_pg": int(id_terapeuta),
            "fecha_sesion": str(fecha_sesion),
            "transcripcion_texto": transcripcion_texto,
            "nota_soap": nota_soap,
            "resumen_automatico_simulado": resumen_automatico,
            "palabras_clave": list(palabras_clave or []),
            "version_actual": nueva_version,
            "creado_en": ahora,
            "actualizado_en": ahora,
        }
        res_ins = db[COLECCION_RESUMENES].insert_one(doc_nuevo)
        mongo_oid = res_ins.inserted_id
        mongo_id = str(mongo_oid)
        fue_nuevo = True

    hist_doc = {
        "id_documento_origen": mongo_id,
        "coleccion_origen": COLECCION_RESUMENES,
        "id_sesion_pg": int(id_sesion),
        "id_paciente_pg": int(id_paciente),
        "id_terapeuta_pg": int(id_terapeuta),
        "version": nueva_version,
        "tipo_evento": "CREACION" if fue_nuevo else "EDICION",
        "nota_extensa_terapeuta": nota_extensa_terapeuta,
        "snapshot_anterior": snapshot_previo,
        "motivo_cambio": motivo_cambio,
        "editado_por_usuario_pg": editado_por_usuario_pg,
        "fecha_edicion": ahora,
    }
    res_hist = db[COLECCION_HISTORIAL].insert_one(hist_doc)

    try:
        with conn_pg.cursor() as cur:
            cur.execute(
                "CALL sp_registrar_referencia_resumen(%s, %s, NULL, NULL)",
                (int(id_sesion), mongo_id),
            )
            id_ref, msg = cur.fetchone()
        if id_ref is None:
            conn_pg.rollback()
            db[COLECCION_HISTORIAL].delete_one({"_id": res_hist.inserted_id})
            if fue_nuevo:
                db[COLECCION_RESUMENES].delete_one({"_id": mongo_oid})
            elif doc_previo is not None:
                db[COLECCION_RESUMENES].update_one({"_id": mongo_oid}, {"$set": doc_previo})
            return None, None, msg or "Error al registrar referencia de resumen; compensado."
        conn_pg.commit()
        return mongo_id, id_ref, msg
    except Exception as exc:
        conn_pg.rollback()
        db[COLECCION_HISTORIAL].delete_one({"_id": res_hist.inserted_id})
        if fue_nuevo:
            db[COLECCION_RESUMENES].delete_one({"_id": mongo_oid})
        elif doc_previo is not None:
            db[COLECCION_RESUMENES].update_one({"_id": mongo_oid}, {"$set": doc_previo})
        return None, None, f"Fallo coordinado SOAP PG-MongoDB (compensado): {exc}"


def eliminar_documento_mongo(coleccion: str, id_hex: str) -> None:
    """Elimina un documento por ObjectId como acción de compensación ante fallo en PostgreSQL."""
    if coleccion in COLECCIONES_REQUERIDAS and ObjectId.is_valid(id_hex):
        obtener_bd_mongo()[coleccion].delete_one({"_id": ObjectId(id_hex)})


def guardar_respuesta_instrumento_coordinada(
    conn_pg: Any,
    id_aplicacion: int,
    doc_respuesta: Dict[str, Any],
    hacer_commit: bool = True,
) -> Tuple[Optional[str], str]:
    """
    Guarda la respuesta completa del instrumento en `cuestionarios_instrumentos`
    y vincula `id_documento_mongo` en PostgreSQL vía `sp_vincular_documento_aplicacion`.
    Con `hacer_commit=False`, permite encadenar los resultados numéricos por dimensión
    dentro de una única transacción atómica en PostgreSQL antes del commit final.
    """
    db = obtener_bd_mongo()
    payload = dict(doc_respuesta)
    payload["tipo_documento"] = "respuesta"
    payload["id_aplicacion_pg"] = int(id_aplicacion)
    payload.setdefault("fecha_respuesta", datetime.now(timezone.utc))

    res_ins = db[COLECCION_CUESTIONARIOS].insert_one(payload)
    mongo_id = str(res_ins.inserted_id)

    try:
        with conn_pg.cursor() as cur:
            cur.execute(
                "CALL sp_vincular_documento_aplicacion(%s, %s, NULL)",
                (int(id_aplicacion), mongo_id),
            )
            (msg,) = cur.fetchone()
        if not msg or msg.lower().startswith(("error", "no se encontró")):
            conn_pg.rollback()
            db[COLECCION_CUESTIONARIOS].delete_one({"_id": res_ins.inserted_id})
            return None, msg or "No se pudo vincular el documento en PostgreSQL; compensado."
        if hacer_commit:
            conn_pg.commit()
        return mongo_id, msg
    except Exception as exc:
        conn_pg.rollback()
        db[COLECCION_CUESTIONARIOS].delete_one({"_id": res_ins.inserted_id})
        return None, f"Fallo coordinado instrumento PG-MongoDB (compensado): {exc}"


# ==============================================================================
# Consultas de Lectura Documental (listas para Fase 5 y gráficas Highcharts Fase 6)
# ==============================================================================
def obtener_plantilla_instrumento(
    id_instrumento_pg: int,
    nombre_instrumento: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Recupera la plantilla dinámica de un instrumento en `cuestionarios_instrumentos`.
    Si aún no existe en la colección (p. ej. base recién inicializada o instrumento nuevo),
    la siembra automáticamente desde el catálogo oficial o genera una plantilla clínica
    estándar para evitar bloqueos al paciente.
    """
    db = obtener_bd_mongo()
    id_inst = int(id_instrumento_pg)
    col = db[COLECCION_CUESTIONARIOS]
    plantilla = col.find_one({"tipo_documento": "plantilla", "id_instrumento_pg": id_inst})
    if plantilla:
        return plantilla

    base = _PLANTILLAS_POR_ID.get(id_inst)
    if base:
        doc_nuevo = dict(base)
    else:
        titulo = nombre_instrumento.strip() or f"Instrumento #{id_inst}"
        doc_nuevo = {
            "tipo_documento": "plantilla",
            "id_instrumento_pg": id_inst,
            "codigo": f"INST-{id_inst}",
            "nombre": titulo,
            "version": "v1.0",
            "descripcion": "Cuestionario psicométrico simulado de seguimiento longitudinal.",
            "escala": {
                "min": 0,
                "max": 3,
                "etiquetas": ["0 - Nunca", "1 - Varios días", "2 - Frecuentemente", "3 - Casi siempre"],
            },
            "umbrales": {"leve": 5, "moderado": 10, "alerta_clinica": 15},
            "preguntas": [
                {"codigo": "Q1", "texto": "Frecuencia con la que has experimentado malestar o tensión durante las últimas dos semanas", "id_dimension_pg": 1, "tipo": "likert"},
                {"codigo": "Q2", "texto": "Grado en que estos síntomas han interferido con tus actividades cotidianas o descanso", "id_dimension_pg": 1, "tipo": "likert"},
                {"codigo": "Q3", "texto": "Dificultad percibida para regular tu estado emocional durante momentos exigentes", "id_dimension_pg": 1, "tipo": "likert"},
                {"codigo": "Q4", "texto": "Comentario abierto: Describe cualquier observación relevante para tu terapeuta", "id_dimension_pg": 1, "tipo": "abierta"},
            ],
        }

    col.insert_one(doc_nuevo)
    return doc_nuevo


def listar_bitacoras_paciente(id_paciente_pg: int, limite: int = 50) -> List[Dict[str, Any]]:
    db = obtener_bd_mongo()
    cursor = (
        db[COLECCION_BITACORAS]
        .find({"id_paciente_pg": int(id_paciente_pg)})
        .sort("fecha_registro", DESCENDING)
        .limit(limite)
    )
    resultados: List[Dict[str, Any]] = []
    for doc in cursor:
        doc["_id_str"] = str(doc["_id"])
        resultados.append(doc)
    return resultados


def obtener_serie_emocional_paciente(id_paciente_pg: int) -> Dict[str, Any]:
    """Devuelve serie temporal ordenada cronológicamente para Highcharts (Jinja2 | tojson)."""
    db = obtener_bd_mongo()
    docs = list(
        db[COLECCION_BITACORAS]
        .find({"id_paciente_pg": int(id_paciente_pg)})
        .sort("fecha_registro", ASCENDING)
    )
    fechas: List[str] = []
    intensidades: List[int] = []
    energias: List[int] = []
    sueno: List[float] = []
    conteo_emociones: Dict[str, int] = {}

    for d in docs:
        fecha = d.get("fecha_registro")
        etiqueta_fecha = fecha.strftime("%Y-%m-%d") if isinstance(fecha, datetime) else str(fecha)[:10]
        fechas.append(etiqueta_fecha)
        intensidades.append(int(d.get("intensidad", 5)))
        energias.append(int(d.get("energia", 5)))
        sueno.append(float(d.get("sueno_horas", 7.0)))
        emocion = d.get("estado_animo", "Neutral")
        conteo_emociones[emocion] = conteo_emociones.get(emocion, 0) + 1

    return {
        "fechas": fechas,
        "intensidades": intensidades,
        "energias": energias,
        "sueno_horas": sueno,
        "distribucion_emociones": [
            {"name": k, "y": v} for k, v in sorted(conteo_emociones.items(), key=lambda x: -x[1])
        ],
    }


def obtener_resumen_soap_por_sesion(id_sesion_pg: int) -> Optional[Dict[str, Any]]:
    db = obtener_bd_mongo()
    doc = db[COLECCION_RESUMENES].find_one({"id_sesion_pg": int(id_sesion_pg)})
    if doc:
        doc["_id_str"] = str(doc["_id"])
    return doc


def listar_historial_ediciones_sesion(id_sesion_pg: int) -> List[Dict[str, Any]]:
    db = obtener_bd_mongo()
    return list(
        db[COLECCION_HISTORIAL]
        .find({"id_sesion_pg": int(id_sesion_pg)})
        .sort("version", DESCENDING)
    )


def obtener_documento_por_id(coleccion: str, id_hex: str) -> Optional[Dict[str, Any]]:
    if coleccion not in COLECCIONES_REQUERIDAS or not ObjectId.is_valid(id_hex):
        return None
    db = obtener_bd_mongo()
    return db[coleccion].find_one({"_id": ObjectId(id_hex)})
