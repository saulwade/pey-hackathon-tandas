<?php
/**
 * Lógica pura de la pasarela (sin funciones de WordPress): se prueba con tests/run.php.
 *
 * @package PeyCoDiGateway
 */

if ( ! defined( 'ABSPATH' ) && ! defined( 'PEY_CODI_TESTING' ) ) {
	exit;
}

/**
 * Validaciones y decisiones que no dependen de WordPress.
 */
final class Pey_CoDi_Logic {

	const STATUSES        = array( 'pending', 'paid', 'expired', 'paid_late' );
	const LOCAL_DEV_HOSTS = array( 'localhost', '127.0.0.1', 'host.docker.internal', '::1' );

	/**
	 * Convierte un monto en pesos (texto o número) a centavos enteros sin errores de punto flotante.
	 * Devuelve null si el monto no es válido (negativo, más de 2 decimales, no numérico).
	 *
	 * @param mixed $amount Monto en pesos.
	 * @return int|null
	 */
	public static function to_cents( $amount ) {
		if ( is_int( $amount ) ) {
			return $amount >= 0 ? $amount * 100 : null;
		}
		if ( is_float( $amount ) ) {
			if ( ! is_finite( $amount ) || $amount < 0 ) {
				return null;
			}
			$amount = sprintf( '%.2f', $amount );
		}
		if ( ! is_string( $amount ) ) {
			return null;
		}
		$amount = trim( $amount );
		if ( ! preg_match( '/^(\d{1,9})(?:\.(\d{1,2}))?$/', $amount, $m ) ) {
			return null;
		}
		$dec = isset( $m[2] ) ? str_pad( $m[2], 2, '0' ) : '00';
		return (int) $m[1] * 100 + (int) $dec;
	}

	/**
	 * Formatea centavos como texto decimal "123.45" (lo que se envía al backend).
	 *
	 * @param int $cents Centavos.
	 * @return string
	 */
	public static function cents_to_decimal( $cents ) {
		$cents = (int) $cents;
		return intdiv( $cents, 100 ) . '.' . str_pad( (string) ( $cents % 100 ), 2, '0', STR_PAD_LEFT );
	}

	/**
	 * Normaliza la URL del backend. Exige https, salvo en modo desarrollo con host local.
	 *
	 * @param string $url      URL capturada.
	 * @param bool   $dev_mode Modo desarrollo.
	 * @return string URL sin diagonal final, o '' si no es válida.
	 */
	public static function normalize_api_base( $url, $dev_mode = false ) {
		$url = trim( (string) $url );
		if ( '' === $url || strlen( $url ) > 300 || preg_match( '/[\s<>"\']/', $url ) ) {
			return '';
		}
		$p = parse_url( $url );
		if ( ! is_array( $p ) || empty( $p['scheme'] ) || empty( $p['host'] ) || isset( $p['user'] ) || isset( $p['pass'] )
			|| isset( $p['query'] ) || isset( $p['fragment'] ) ) {
			return '';
		}
		$scheme = strtolower( $p['scheme'] );
		$host   = strtolower( trim( $p['host'], '[]' ) );
		if ( 'https' !== $scheme && ! ( 'http' === $scheme && $dev_mode && in_array( $host, self::LOCAL_DEV_HOSTS, true ) ) ) {
			return '';
		}
		return rtrim( $url, '/' );
	}

	/**
	 * ¿Es un Store ID válido? (mismo patrón que el backend).
	 *
	 * @param string $id Store ID.
	 * @return bool
	 */
	public static function valid_store_id( $id ) {
		return is_string( $id ) && 1 === preg_match( '/^[A-Za-z0-9_-]{3,40}$/', $id );
	}

	/**
	 * ¿Tiene forma de token de tienda? (HMAC-SHA256 en hexadecimal).
	 *
	 * @param string $token Token.
	 * @return bool
	 */
	public static function valid_store_token( $token ) {
		return is_string( $token ) && 1 === preg_match( '/^[a-f0-9]{64}$/', $token );
	}

	/**
	 * ¿Es un ID de orden del backend válido?
	 *
	 * @param mixed $id ID.
	 * @return bool
	 */
	public static function valid_backend_order_id( $id ) {
		return is_string( $id ) && 1 === preg_match( '/^[A-Za-z0-9_-]{1,40}$/', $id );
	}

	/**
	 * Referencia idempotente que se manda al backend: (pedido, total) = una referencia. Si el cliente regresa
	 * y cambia el carrito, WooCommerce reutiliza el mismo pedido con otro total: entonces es otra referencia
	 * (el backend rechazaría la misma referencia con otro monto).
	 *
	 * La clave de sitio evita choques cuando varias instalaciones comparten el mismo ID de tienda (p. ej. cada
	 * demo de WordPress Playground empieza con el pedido #1): sin ella, el pedido #15 de un sitio reutilizaría
	 * la orden —y el pago— del pedido #15 de otro.
	 *
	 * @param int    $order_id ID del pedido.
	 * @param int    $cents    Total en centavos.
	 * @param string $site_key Clave aleatoria de esta instalación (vacía = formato anterior).
	 * @return string
	 */
	public static function reference_for( $order_id, $cents, $site_key = '' ) {
		$site = self::valid_site_key( $site_key ) ? $site_key . '-' : '';
		return 'WC-' . $site . (int) $order_id . '-' . (int) $cents;
	}

	/**
	 * ¿Clave de sitio válida? (alfanumérica, 6 a 16; cabe en la referencia del backend de 60 caracteres).
	 *
	 * @param mixed $key Clave.
	 * @return bool
	 */
	public static function valid_site_key( $key ) {
		return is_string( $key ) && 1 === preg_match( '/^[A-Za-z0-9]{6,16}$/', $key );
	}

	/**
	 * Segundos que le quedan al QR (0 si ya venció o no se conoce).
	 *
	 * @param int $expires_at Unix de vencimiento.
	 * @param int $now        Unix actual.
	 * @return int
	 */
	public static function seconds_left( $expires_at, $now ) {
		return max( 0, (int) $expires_at - (int) $now );
	}

	/**
	 * ¿Imagen PNG en base64 razonable? (evita inyectar cualquier cosa en el atributo src).
	 *
	 * @param mixed $b64 Cadena base64.
	 * @return bool
	 */
	public static function valid_png_base64( $b64 ) {
		if ( ! is_string( $b64 ) || '' === $b64 || strlen( $b64 ) > 400000 || ! preg_match( '/^[A-Za-z0-9+\/]+={0,2}$/', $b64 ) ) {
			return false;
		}
		$bin = base64_decode( $b64, true ); // phpcs:ignore WordPress.PHP.DiscouragedPHPFunctions.obfuscation_base64_decode
		return false !== $bin && 0 === strpos( $bin, "\x89PNG\r\n\x1a\n" );
	}

	/**
	 * Valida la respuesta de POST /orders contra el pedido.
	 *
	 * @param mixed $data           JSON decodificado.
	 * @param int   $expected_cents Total del pedido en centavos.
	 * @return array|string Datos limpios o código de error.
	 */
	public static function validate_created( $data, $expected_cents ) {
		if ( ! is_array( $data ) ) {
			return 'invalid_response';
		}
		if ( ! self::valid_backend_order_id( $data['orderId'] ?? null ) ) {
			return 'invalid_order_id';
		}
		$check = self::check_amount_currency( $data, $expected_cents );
		if ( true !== $check ) {
			return $check;
		}
		$status = $data['status'] ?? '';
		if ( ! in_array( $status, self::STATUSES, true ) ) {
			return 'invalid_status';
		}
		$qr = $data['qrString'] ?? '';
		if ( ! is_string( $qr ) || '' === $qr || strlen( $qr ) > 2000 ) {
			return 'invalid_qr';
		}
		$img = $data['qrImage'] ?? '';
		return array(
			'order_id'   => $data['orderId'],
			'status'     => $status,
			'qr_string'  => $qr,
			'qr_image'   => self::valid_png_base64( $img ) ? $img : '',
			'expires_at' => isset( $data['expiresAt'] ) && is_int( $data['expiresAt'] ) ? $data['expiresAt'] : 0,
		);
	}

	/**
	 * Decide qué hacer con la respuesta de GET /orders/{id}.
	 * Solo devuelve 'paid' / 'paid_late' si el backend confirma ese estado por el total EXACTO en MXN
	 * y para la misma orden que guardamos. Cualquier inconsistencia -> 'invalid' (no se marca nada).
	 *
	 * @param mixed  $data           JSON decodificado.
	 * @param string $expected_id    ID de orden del backend guardado en el pedido.
	 * @param int    $expected_cents Total del pedido en centavos.
	 * @return string pending|paid|paid_late|expired|invalid
	 */
	public static function evaluate_status( $data, $expected_id, $expected_cents ) {
		if ( ! is_array( $data ) || ! isset( $data['orderId'] ) || ! is_string( $expected_id ) || '' === $expected_id
			|| ! hash_equals( $expected_id, (string) $data['orderId'] ) ) {
			return 'invalid';
		}
		$status = $data['status'] ?? '';
		if ( ! in_array( $status, self::STATUSES, true ) ) {
			return 'invalid';
		}
		if ( true !== self::check_amount_currency( $data, $expected_cents ) ) {
			return 'invalid';
		}
		return $status;
	}

	/**
	 * Monto en centavos y moneda MXN deben coincidir exactamente.
	 *
	 * @param array $data           Respuesta.
	 * @param int   $expected_cents Centavos esperados.
	 * @return true|string
	 */
	private static function check_amount_currency( array $data, $expected_cents ) {
		if ( ! is_int( $expected_cents ) || $expected_cents <= 0 ) {
			return 'invalid_expected';
		}
		if ( 'MXN' !== ( $data['currency'] ?? null ) ) {
			return 'invalid_currency';
		}
		if ( ! isset( $data['amountCents'] ) || ! is_int( $data['amountCents'] ) || $data['amountCents'] !== $expected_cents ) {
			return 'amount_mismatch';
		}
		if ( isset( $data['amountMxn'] ) && self::to_cents( is_float( $data['amountMxn'] ) || is_int( $data['amountMxn'] ) ? $data['amountMxn'] : (string) $data['amountMxn'] ) !== $expected_cents ) {
			return 'amount_mismatch';
		}
		return true;
	}

	/**
	 * ¿Un pago confirmado (a tiempo o tardío) cae sobre un pedido que ya no se puede surtir sin revisión?
	 * WooCommerce cancela solo los pedidos pendientes al vencer "Mantener inventario" (60 min por defecto, igual que
	 * la vigencia del QR): un pago a tiempo puede llegar a un pedido cancelado cuyo inventario ya se liberó, y
	 * payment_complete() lo pasaría a "procesando" sin aviso.
	 *
	 * @param string $status    paid|paid_late.
	 * @param string $wc_status Estado del pedido en WooCommerce (sin prefijo wc-).
	 * @return bool
	 */
	public static function payment_needs_review( $status, $wc_status ) {
		return in_array( $status, array( 'paid', 'paid_late' ), true ) && in_array( $wc_status, array( 'cancelled', 'refunded' ), true );
	}

	/**
	 * ¿El candado de "marcar pagado" quedó abandonado (el proceso murió antes de liberarlo)?
	 *
	 * @param mixed $locked_at Unix guardado en el candado.
	 * @param int   $now       Unix actual.
	 * @param int   $ttl       Segundos tras los cuales se considera abandonado.
	 * @return bool
	 */
	public static function lock_is_stale( $locked_at, $now, $ttl = 120 ) {
		return ! is_numeric( $locked_at ) || (int) $now - (int) $locked_at > $ttl;
	}

	/**
	 * Clave de rastreo segura para notas (solo alfanuméricos, máx. 40).
	 *
	 * @param mixed $key Clave.
	 * @return string
	 */
	public static function clean_tracking_key( $key ) {
		if ( ! is_string( $key ) ) {
			return '';
		}
		return substr( preg_replace( '/[^A-Za-z0-9]/', '', $key ), 0, 40 );
	}
}
