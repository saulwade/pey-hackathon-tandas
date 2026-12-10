<?php
/**
 * Pruebas ligeras de la lógica pura del plugin (sin WordPress). Uso: php code/bounty-woocommerce/tests/run.php
 */
define( 'PEY_CODI_TESTING', true );
require __DIR__ . '/../pey-codi-gateway/includes/class-pey-codi-logic.php';

$fails = 0;
$count = 0;
function check( $cond, $name ) {
	global $fails, $count;
	$count++;
	if ( ! $cond ) {
		$fails++;
		fwrite( STDERR, "FALLA: $name\n" );
	}
}

$L = 'Pey_CoDi_Logic';

// Pago sobre pedido cancelado (también a tiempo: WooCommerce cancela pendientes a los 60 min) -> revisión.
check( true === $L::payment_needs_review( 'paid', 'cancelled' ), 'pago a tiempo sobre cancelado -> revisión' );
check( true === $L::payment_needs_review( 'paid_late', 'refunded' ), 'pago tardío sobre reembolsado -> revisión' );
check( false === $L::payment_needs_review( 'paid', 'pending' ), 'pago normal no va a revisión' );
check( false === $L::payment_needs_review( 'expired', 'cancelled' ), 'sin pago no hay revisión' );
// Candado abandonado.
check( false === $L::lock_is_stale( 1000, 1060 ), 'candado reciente sigue vigente' );
check( true === $L::lock_is_stale( 1000, 1200 ), 'candado viejo se recupera' );
check( true === $L::lock_is_stale( false, 1200 ), 'candado ilegible se recupera' );

// to_cents.
check( 12345 === $L::to_cents( '123.45' ), 'texto con 2 decimales' );
check( 1050 === $L::to_cents( '10.5' ), 'texto con 1 decimal' );
check( 29 === $L::to_cents( 0.29 ), 'float sin error de redondeo' );
check( 10000 === $L::to_cents( 100 ), 'entero' );
check( null === $L::to_cents( '1.005' ), 'rechaza 3 decimales' );
check( null === $L::to_cents( '-1' ), 'rechaza negativos' );
check( null === $L::to_cents( '1e3' ), 'rechaza notación científica' );
check( null === $L::to_cents( NAN ), 'rechaza NaN' );
check( null === $L::to_cents( array() ), 'rechaza arreglos' );
check( '123.05' === $L::cents_to_decimal( 12305 ), 'cents_to_decimal' );
check( '0.01' === $L::cents_to_decimal( 1 ), 'cents_to_decimal 1 centavo' );

// URL del backend.
check( 'https://abc.execute-api.us-east-1.amazonaws.com/prod' === $L::normalize_api_base( 'https://abc.execute-api.us-east-1.amazonaws.com/prod/' ), 'https ok' );
check( '' === $L::normalize_api_base( 'http://abc.com' ), 'http rechazado' );
check( '' === $L::normalize_api_base( 'http://abc.com', true ), 'http no local rechazado aun en dev' );
check( 'http://host.docker.internal:8787' === $L::normalize_api_base( 'http://host.docker.internal:8787', true ), 'http local en dev' );
check( '' === $L::normalize_api_base( 'http://localhost:8787', false ), 'http local sin dev rechazado' );
check( '' === $L::normalize_api_base( 'https://user:pass@abc.com' ), 'credenciales en URL rechazadas' );
check( '' === $L::normalize_api_base( 'https://abc.com/x?y=1' ), 'query rechazada' );
check( '' === $L::normalize_api_base( 'javascript:alert(1)' ), 'javascript rechazado' );
check( '' === $L::normalize_api_base( 'https://abc.com/"><script>' ), 'caracteres peligrosos' );

// IDs y token.
check( $L::valid_store_id( 'tienda-demo' ) && ! $L::valid_store_id( 'ab' ) && ! $L::valid_store_id( 'a b c' ), 'store id' );
check( $L::valid_store_token( str_repeat( 'a1', 32 ) ) && ! $L::valid_store_token( 'xyz' ), 'store token' );
check( $L::valid_backend_order_id( 'abc123' ) && ! $L::valid_backend_order_id( '../x' ) && ! $L::valid_backend_order_id( 5 ), 'order id' );
check( 'WC-42-12345' === $L::reference_for( 42, 12345 ), 'referencia' );
check( 'WC-ab12CD34-42-12345' === $L::reference_for( 42, 12345, 'ab12CD34' ), 'referencia con clave de sitio' );
check( 'WC-42-12345' === $L::reference_for( 42, 12345, 'x-y' ), 'clave de sitio inválida se ignora' );
check( $L::reference_for( 15, 100, 'sitioAAAA' ) !== $L::reference_for( 15, 100, 'sitioBBBB' ), 'dos sitios, mismo pedido: referencias distintas' );
check( 1 === preg_match( '/^[A-Za-z0-9._:#\/-]{1,60}$/', $L::reference_for( 999999999, 5000000, str_repeat( 'z', 16 ) ) ), 'referencia larga cabe en el contrato' );
check( ! $L::valid_site_key( '' ) && ! $L::valid_site_key( 'abc' ) && ! $L::valid_site_key( 123456 ), 'clave de sitio inválida' );
check( 90 === $L::seconds_left( 1090, 1000 ) && 0 === $L::seconds_left( 900, 1000 ) && 0 === $L::seconds_left( 0, 1000 ), 'segundos restantes' );

// PNG.
$png = base64_encode( "\x89PNG\r\n\x1a\n" . 'datos' );
check( $L::valid_png_base64( $png ), 'png válido' );
check( ! $L::valid_png_base64( base64_encode( '<svg onload=alert(1)>' ) ), 'no-png rechazado' );
check( ! $L::valid_png_base64( 'abc"onerror=' ), 'base64 inválido' );

// Respuesta de creación.
$ok = array( 'orderId' => 'o1', 'status' => 'pending', 'amountMxn' => 123.45, 'amountCents' => 12345, 'currency' => 'MXN', 'qrString' => '0002...', 'qrImage' => $png, 'expiresAt' => 1800000000 );
$r  = $L::validate_created( $ok, 12345 );
check( is_array( $r ) && 'o1' === $r['order_id'] && $png === $r['qr_image'], 'creación válida' );
check( 'amount_mismatch' === $L::validate_created( array_merge( $ok, array( 'amountCents' => 12344 ) ), 12345 ), 'monto distinto' );
check( 'amount_mismatch' === $L::validate_created( array_merge( $ok, array( 'amountMxn' => 1.0 ) ), 12345 ), 'amountMxn incoherente' );
check( 'amount_mismatch' === $L::validate_created( array_merge( $ok, array( 'amountCents' => '12345' ) ), 12345 ), 'amountCents como texto' );
check( 'invalid_currency' === $L::validate_created( array_merge( $ok, array( 'currency' => 'USD' ) ), 12345 ), 'moneda' );
check( 'invalid_qr' === $L::validate_created( array_merge( $ok, array( 'qrString' => '' ) ), 12345 ), 'sin qr' );
check( 'invalid_order_id' === $L::validate_created( array_merge( $ok, array( 'orderId' => '<b>' ) ), 12345 ), 'order id malo' );
check( 'invalid_response' === $L::validate_created( 'x', 12345 ), 'no arreglo' );
$r = $L::validate_created( array_merge( $ok, array( 'qrImage' => 'PHN2Zz4=' ) ), 12345 );
check( is_array( $r ) && '' === $r['qr_image'], 'imagen no PNG se descarta' );

// Evaluación de estado: solo paid si coincide todo.
$st = array( 'orderId' => 'o1', 'status' => 'paid', 'amountMxn' => 123.45, 'amountCents' => 12345, 'currency' => 'MXN' );
check( 'paid' === $L::evaluate_status( $st, 'o1', 12345 ), 'pagado ok' );
check( 'paid_late' === $L::evaluate_status( array_merge( $st, array( 'status' => 'paid_late' ) ), 'o1', 12345 ), 'pago tardío' );
check( 'invalid' === $L::evaluate_status( $st, 'o2', 12345 ), 'orden ajena' );
check( 'invalid' === $L::evaluate_status( $st, 'o1', 12346 ), 'total distinto' );
check( 'invalid' === $L::evaluate_status( array_merge( $st, array( 'currency' => 'USD' ) ), 'o1', 12345 ), 'moneda distinta' );
check( 'invalid' === $L::evaluate_status( array_diff_key( $st, array( 'currency' => 1 ) ), 'o1', 12345 ), 'sin moneda' );
check( 'invalid' === $L::evaluate_status( array_merge( $st, array( 'status' => 'PAID' ) ), 'o1', 12345 ), 'estado desconocido' );
check( 'invalid' === $L::evaluate_status( $st, '', 12345 ), 'sin id guardado' );
check( 'pending' === $L::evaluate_status( array_merge( $st, array( 'status' => 'pending' ) ), 'o1', 12345 ), 'pendiente' );
check( 'expired' === $L::evaluate_status( array_merge( $st, array( 'status' => 'expired' ) ), 'o1', 12345 ), 'expirado' );

// Clave de rastreo.
check( 'ABC123' === $L::clean_tracking_key( 'ABC-123<script>' ) || 'ABC123script' === $L::clean_tracking_key( 'ABC-123<script>' ), 'rastreo limpio' );
check( '' === $L::clean_tracking_key( null ), 'rastreo nulo' );

echo "$count pruebas, $fails fallas\n";
exit( $fails ? 1 : 0 );
