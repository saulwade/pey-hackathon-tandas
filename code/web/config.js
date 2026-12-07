/*
 * Configuración de EJEMPLO para desarrollo local. En el deploy (S3 + CloudFront) la infra SOBRESCRIBE este archivo con
 *   window.TANDA_CONFIG = {"apiBase": "https://<api-id>.execute-api.<region>.amazonaws.com/prod/"};
 * apiBase puede llevar o no "/" final. Vacío = mismo origen: así funciona con code/web/dev/mock_server.py,
 * que sirve el front y el API simulado en http://127.0.0.1:8787/.
 * Prioridad en app.js: ?api= (solo local) > TANDA_CONFIG.apiBase > TANDA_API_BASE > mismo origen.
 */
window.TANDA_CONFIG = window.TANDA_CONFIG || { apiBase: "" };
