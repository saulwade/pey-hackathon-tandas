<?php
/**
 * Pasarela WooCommerce "CoDi (Pey)".
 *
 * @package PeyCoDiGateway
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Cobra con QR CoDi a través del backend propio (AWS Lambda + API Gateway + DynamoDB) que habla con Pey.
 * El plugin nunca ve la API key de Pey: solo un token de tienda (HMAC) para su backend.
 */
class WC_Gateway_Pey_CoDi extends WC_Payment_Gateway {

	const ID             = 'pey_codi';
	const META_ORDER     = '_pey_codi_order_id';
	const META_QR_STRING = '_pey_codi_qr_string';
	const META_QR_IMAGE  = '_pey_codi_qr_image';
	const META_EXPIRES   = '_pey_codi_expires_at';
	const META_STATE     = '_pey_codi_state';
	const META_TRACKING  = '_pey_codi_tracking_key';
	const POLL_THROTTLE  = 3; // segundos mínimos entre consultas al backend por pedido.

	/**
	 * Constructor.
	 */
	public function __construct() {
		$this->id                 = self::ID;
		$this->method_title       = __( 'CoDi (Pey)', 'pey-codi-gateway' );
		$this->method_description = __( 'Cobra con un código QR CoDi: el cliente paga desde la app de su banco y el pedido se confirma solo cuando tu backend verifica el pago con Pey por el total exacto.', 'pey-codi-gateway' );
		$this->has_fields         = false;
		$this->supports           = array( 'products' );
		$this->icon               = '';

		$this->init_form_fields();
		$this->init_settings();

		$this->title       = $this->get_option( 'title', __( 'Pagar con CoDi', 'pey-codi-gateway' ) );
		$this->description = $this->get_option( 'description' );
		$this->enabled     = $this->get_option( 'enabled', 'no' );

		add_action( 'woocommerce_update_options_payment_gateways_' . $this->id, array( $this, 'process_admin_options' ) );
		add_action( 'woocommerce_receipt_' . $this->id, array( $this, 'receipt_page' ) );
		add_action( 'woocommerce_thankyou_' . $this->id, array( $this, 'thankyou_page' ) );
	}

	/**
	 * Campos de configuración (WooCommerce → Ajustes → Pagos → CoDi (Pey)).
	 */
	public function init_form_fields() {
		$this->form_fields = array(
			'enabled'     => array(
				'title'   => __( 'Activar/Desactivar', 'pey-codi-gateway' ),
				'type'    => 'checkbox',
				'label'   => __( 'Activar pagos con CoDi', 'pey-codi-gateway' ),
				'default' => 'no',
			),
			'title'       => array(
				'title'       => __( 'Título', 'pey-codi-gateway' ),
				'type'        => 'text',
				'description' => __( 'Lo que ve el cliente al pagar.', 'pey-codi-gateway' ),
				'default'     => __( 'Pagar con CoDi', 'pey-codi-gateway' ),
				'desc_tip'    => true,
			),
			'description' => array(
				'title'   => __( 'Descripción', 'pey-codi-gateway' ),
				'type'    => 'textarea',
				'default' => __( 'Escanea un código QR con la app de tu banco. Sin tarjeta y sin comisiones para ti.', 'pey-codi-gateway' ),
			),
			'api_base'    => array(
				'title'       => __( 'URL del backend', 'pey-codi-gateway' ),
				'type'        => 'text',
				'description' => __( 'La salida ApiUrl de tu despliegue con AWS CDK. Debe ser https.', 'pey-codi-gateway' ),
				'placeholder' => 'https://xxxx.execute-api.us-east-1.amazonaws.com/prod',
			),
			'store_id'    => array(
				'title'       => __( 'ID de tienda', 'pey-codi-gateway' ),
				'type'        => 'text',
				'description' => __( 'Letras, números, guion y guion bajo (3 a 40).', 'pey-codi-gateway' ),
			),
			'store_token' => array(
				'title'       => __( 'Token de tienda', 'pey-codi-gateway' ),
				'type'        => 'pey_secret',
				'description' => __( 'Se guarda en la base de datos de WordPress y nunca se vuelve a mostrar en pantalla. Déjalo vacío para conservar el actual. También puedes definir la constante PEY_CODI_STORE_TOKEN en wp-config.php.', 'pey-codi-gateway' ),
			),
			'dev_mode'    => array(
				'title'       => __( 'Modo desarrollo', 'pey-codi-gateway' ),
				'type'        => 'checkbox',
				'label'       => __( 'Permitir http solo hacia localhost / host.docker.internal (pruebas locales)', 'pey-codi-gateway' ),
				'default'     => 'no',
			),
		);
	}

	// ------------------------------------------------------------------ ajustes.

	/**
	 * Campo de secreto: nunca imprime el valor guardado en el HTML.
	 *
	 * @param string $key  Clave.
	 * @param array  $data Definición.
	 * @return string
	 */
	public function generate_pey_secret_html( $key, $data ) {
		$field_key = $this->get_field_key( $key );
		$has       = '' !== $this->get_store_token();
		ob_start();
		?>
		<tr valign="top">
			<th scope="row" class="titledesc">
				<label for="<?php echo esc_attr( $field_key ); ?>"><?php echo esc_html( $data['title'] ); ?></label>
			</th>
			<td class="forminp">
				<input class="input-text regular-input" type="password" autocomplete="new-password"
					name="<?php echo esc_attr( $field_key ); ?>" id="<?php echo esc_attr( $field_key ); ?>" value=""
					placeholder="<?php echo esc_attr( $has ? __( '•••••• guardado', 'pey-codi-gateway' ) : '' ); ?>" />
				<p class="description"><?php echo esc_html( $data['description'] ); ?></p>
			</td>
		</tr>
		<?php
		return ob_get_clean();
	}

	/**
	 * Valida el token: vacío = conservar; si no, 64 hex.
	 *
	 * @param string $key   Clave.
	 * @param string $value Valor enviado.
	 * @return string
	 */
	public function validate_pey_secret_field( $key, $value ) {
		$value = is_string( $value ) ? trim( wp_unslash( $value ) ) : '';
		if ( '' === $value ) {
			return (string) $this->get_option( $key, '' );
		}
		if ( ! Pey_CoDi_Logic::valid_store_token( $value ) ) {
			WC_Admin_Settings::add_error( __( 'El token de tienda no tiene el formato esperado (64 caracteres hexadecimales). Se conservó el anterior.', 'pey-codi-gateway' ) );
			return (string) $this->get_option( $key, '' );
		}
		return $value;
	}

	/**
	 * Valida la URL del backend.
	 *
	 * @param string $key   Clave.
	 * @param string $value Valor.
	 * @return string
	 */
	public function validate_api_base_field( $key, $value ) {
		$value = is_string( $value ) ? trim( wp_unslash( $value ) ) : '';
		if ( '' === $value ) {
			return '';
		}
		// phpcs:ignore WordPress.Security.NonceVerification.Missing -- WooCommerce verifica el nonce del formulario de ajustes.
		$dev  = ! empty( $_POST[ $this->get_field_key( 'dev_mode' ) ] );
		$norm = Pey_CoDi_Logic::normalize_api_base( esc_url_raw( $value, array( 'http', 'https' ) ), $dev );
		if ( '' === $norm ) {
			WC_Admin_Settings::add_error( __( 'La URL del backend debe ser https (http solo en modo desarrollo hacia un host local).', 'pey-codi-gateway' ) );
			return (string) $this->get_option( $key, '' );
		}
		return $norm;
	}

	/**
	 * Valida el ID de tienda.
	 *
	 * @param string $key   Clave.
	 * @param string $value Valor.
	 * @return string
	 */
	public function validate_store_id_field( $key, $value ) {
		$value = is_string( $value ) ? sanitize_text_field( wp_unslash( $value ) ) : '';
		if ( '' !== $value && ! Pey_CoDi_Logic::valid_store_id( $value ) ) {
			WC_Admin_Settings::add_error( __( 'El ID de tienda solo admite letras, números, guion y guion bajo (3 a 40).', 'pey-codi-gateway' ) );
			return (string) $this->get_option( $key, '' );
		}
		return $value;
	}

	/**
	 * Token de tienda (constante en wp-config tiene prioridad).
	 *
	 * @return string
	 */
	private function get_store_token() {
		if ( defined( 'PEY_CODI_STORE_TOKEN' ) && Pey_CoDi_Logic::valid_store_token( PEY_CODI_STORE_TOKEN ) ) {
			return PEY_CODI_STORE_TOKEN;
		}
		return (string) $this->get_option( 'store_token', '' );
	}

	/**
	 * ¿Configurada y la tienda cobra en MXN?
	 *
	 * @return bool
	 */
	public function is_available() {
		if ( ! parent::is_available() || 'MXN' !== get_woocommerce_currency() ) {
			return false;
		}
		return '' !== $this->api_base() && Pey_CoDi_Logic::valid_store_id( $this->get_option( 'store_id' ) ) && '' !== $this->get_store_token();
	}

	/**
	 * URL base validada.
	 *
	 * @return string
	 */
	private function api_base() {
		return Pey_CoDi_Logic::normalize_api_base( $this->get_option( 'api_base' ), 'yes' === $this->get_option( 'dev_mode' ) );
	}

	// --------------------------------------------------------------- backend.

	/**
	 * Llama al backend con timeout, sin redirecciones y validando la respuesta.
	 *
	 * @param string     $method GET|POST.
	 * @param string     $path   Ruta (/orders...).
	 * @param array|null $body   Cuerpo JSON.
	 * @return array|WP_Error
	 */
	private function call( $method, $path, $body = null ) {
		$base = $this->api_base();
		if ( '' === $base ) {
			return new WP_Error( 'pey_codi_config', 'api_base inválida' );
		}
		$args = array(
			'method'      => $method,
			'timeout'     => 15,
			'redirection' => 0,
			'sslverify'   => true,
			'user-agent'  => 'PeyCoDiGateway/' . PEY_CODI_VERSION . '; WooCommerce',
			'headers'     => array(
				'Content-Type'  => 'application/json',
				'Accept'        => 'application/json',
				'X-Store-Id'    => (string) $this->get_option( 'store_id' ),
				'X-Store-Token' => $this->get_store_token(),
			),
		);
		if ( null !== $body ) {
			$args['body'] = wp_json_encode( $body );
		}
		$res = wp_remote_request( $base . $path, $args );
		if ( is_wp_error( $res ) ) {
			$this->log( 'error', sprintf( '%s %s: error de red (%s)', $method, $path, $res->get_error_code() ) );
			return $res;
		}
		$code = (int) wp_remote_retrieve_response_code( $res );
		$data = json_decode( (string) wp_remote_retrieve_body( $res ), true );
		if ( $code < 200 || $code >= 300 || ! is_array( $data ) ) {
			$err = is_array( $data ) && isset( $data['error'] ) && is_string( $data['error'] ) ? sanitize_key( $data['error'] ) : 'http_' . $code;
			$this->log( 'warning', sprintf( '%s %s: HTTP %d %s', $method, $path, $code, $err ) );
			return new WP_Error( 'pey_codi_backend', $err, array( 'status' => $code ) );
		}
		return $data;
	}

	/**
	 * Bitácora de WooCommerce (sin tokens ni datos personales).
	 *
	 * @param string $level   Nivel.
	 * @param string $message Mensaje.
	 */
	private function log( $level, $message ) {
		if ( function_exists( 'wc_get_logger' ) ) {
			wc_get_logger()->log( $level, $message, array( 'source' => 'pey-codi' ) );
		}
	}

	/**
	 * Clave aleatoria de esta instalación (se crea una vez). Hace única la referencia aunque dos sitios
	 * compartan ID de tienda y numeración de pedidos (p. ej. demos de WordPress Playground).
	 *
	 * @return string
	 */
	public static function site_key() {
		$key = get_option( 'pey_codi_site_key', '' );
		if ( ! Pey_CoDi_Logic::valid_site_key( $key ) ) {
			$key = wp_generate_password( 10, false, false );
			if ( ! add_option( 'pey_codi_site_key', $key, '', 'yes' ) ) {
				update_option( 'pey_codi_site_key', $key );
			}
		}
		return $key;
	}

	/**
	 * Total del pedido en centavos (null si no es representable).
	 *
	 * @param WC_Order $order Pedido.
	 * @return int|null
	 */
	public static function order_cents( $order ) {
		return Pey_CoDi_Logic::to_cents( wc_format_decimal( $order->get_total(), 2 ) );
	}

	// ------------------------------------------------------------------ pago.

	/**
	 * Crea (o reutiliza, por referencia) la orden en el backend y manda al cliente a la página con el QR.
	 *
	 * @param int $order_id ID del pedido.
	 * @return array
	 */
	public function process_payment( $order_id ) {
		$order = wc_get_order( $order_id );
		if ( ! $order ) {
			return array( 'result' => 'failure' );
		}
		$result = $this->create_backend_order( $order );
		if ( is_wp_error( $result ) ) {
			wc_add_notice( esc_html( $this->customer_error( $result ) ), 'error' );
			return array( 'result' => 'failure' );
		}
		if ( ! $order->has_status( 'pending' ) ) {
			$order->update_status( 'pending', __( 'Esperando pago con CoDi.', 'pey-codi-gateway' ) );
		} else {
			$order->add_order_note( __( 'QR CoDi generado. Esperando pago.', 'pey-codi-gateway' ) );
		}
		return array(
			'result'   => 'success',
			'redirect' => $order->get_checkout_payment_url( true ),
		);
	}

	/**
	 * POST /orders + validación estricta de la respuesta.
	 *
	 * @param WC_Order $order Pedido.
	 * @return true|WP_Error
	 */
	public function create_backend_order( $order ) {
		if ( 'MXN' !== $order->get_currency() ) {
			return new WP_Error( 'pey_codi_currency', 'currency' );
		}
		$cents = self::order_cents( $order );
		if ( null === $cents || $cents <= 0 ) {
			return new WP_Error( 'pey_codi_amount', 'amount' );
		}
		$data = $this->call(
			'POST',
			'/orders',
			array(
				'amountMxn'   => Pey_CoDi_Logic::cents_to_decimal( $cents ),
				'reference'   => Pey_CoDi_Logic::reference_for( $order->get_id(), $cents, self::site_key() ),
				/* translators: %s: número de pedido. */
				'description' => sprintf( __( 'Pedido %s', 'pey-codi-gateway' ), $order->get_order_number() ),
			)
		);
		if ( is_wp_error( $data ) ) {
			return $data;
		}
		$clean = Pey_CoDi_Logic::validate_created( $data, $cents );
		if ( ! is_array( $clean ) ) {
			$this->log( 'error', 'Respuesta de POST /orders rechazada: ' . $clean );
			return new WP_Error( 'pey_codi_invalid', $clean );
		}
		$order->update_meta_data( self::META_ORDER, $clean['order_id'] );
		$order->update_meta_data( self::META_QR_STRING, $clean['qr_string'] );
		$order->update_meta_data( self::META_QR_IMAGE, $clean['qr_image'] );
		$order->update_meta_data( self::META_EXPIRES, (int) $clean['expires_at'] );
		$order->update_meta_data( self::META_STATE, $clean['status'] );
		$order->set_transaction_id( '' );
		$order->save();
		return true;
	}

	/**
	 * Mensaje para el cliente según el error.
	 *
	 * @param WP_Error $err Error.
	 * @return string
	 */
	private function customer_error( $err ) {
		switch ( $err->get_error_message() ) {
			case 'currency':
				return __( 'CoDi solo acepta pagos en pesos mexicanos (MXN).', 'pey-codi-gateway' );
			case 'bad_amount':
			case 'amount':
				return __( 'El total del pedido no se puede cobrar con CoDi.', 'pey-codi-gateway' );
			case 'order_in_progress':
				return __( 'Ya estamos generando tu código QR. Espera unos segundos e intenta de nuevo.', 'pey-codi-gateway' );
			default:
				return __( 'No pudimos generar el cobro con CoDi. Intenta de nuevo en un momento.', 'pey-codi-gateway' );
		}
	}

	// ------------------------------------------------------------- páginas.

	/**
	 * Página de pago (order-pay): muestra el QR y sondea el estado.
	 *
	 * @param int $order_id ID.
	 */
	public function receipt_page( $order_id ) {
		$order = wc_get_order( $order_id );
		if ( $order ) {
			$this->render_qr_box( $order );
		}
	}

	/**
	 * Página de "gracias": si aún no está pagado, muestra el QR también.
	 *
	 * @param int $order_id ID.
	 */
	public function thankyou_page( $order_id ) {
		$order = wc_get_order( $order_id );
		if ( $order && ! $order->is_paid() ) {
			$this->render_qr_box( $order );
		}
	}

	/**
	 * Caja con el QR (todo escapado) + script de sondeo encolado con nonce.
	 * Móvil primero: QR grande que se ajusta al ancho, pasos numerados, cuenta regresiva y ayuda para pagar
	 * desde el mismo celular (descargar la imagen o copiar el código).
	 *
	 * @param WC_Order $order Pedido.
	 */
	private function render_qr_box( $order ) {
		if ( self::ID !== $order->get_payment_method() ) {
			return;
		}
		$img     = (string) $order->get_meta( self::META_QR_IMAGE );
		$qr      = (string) $order->get_meta( self::META_QR_STRING );
		$expires = (int) $order->get_meta( self::META_EXPIRES );
		$paid    = $order->is_paid();
		$has_img = '' !== $img && Pey_CoDi_Logic::valid_png_base64( $img );
		$left    = Pey_CoDi_Logic::seconds_left( $expires, time() );
		wp_enqueue_style( 'pey-codi', PEY_CODI_URL . 'assets/css/pey-codi.css', array(), PEY_CODI_VERSION );
		?>
		<section class="pey-codi-box<?php echo $paid ? ' is-paid' : ''; ?>" id="pey-codi-box" data-left="<?php echo esc_attr( (string) $left ); ?>">
			<h2 class="pey-codi-title"><?php esc_html_e( 'Paga con CoDi', 'pey-codi-gateway' ); ?></h2>
			<p class="pey-codi-total"><span class="pey-codi-total-label"><?php esc_html_e( 'Total a pagar', 'pey-codi-gateway' ); ?></span>
				<strong><?php echo wp_kses_post( $order->get_formatted_order_total() ); ?></strong></p>
			<?php if ( ! $paid ) : ?>
				<?php if ( $has_img ) : ?>
					<img id="pey-codi-qr" class="pey-codi-qr" alt="<?php esc_attr_e( 'Código QR CoDi para pagar este pedido', 'pey-codi-gateway' ); ?>"
						width="320" height="320" src="<?php echo esc_attr( 'data:image/png;base64,' . $img ); ?>" />
				<?php endif; ?>
				<p class="pey-codi-expires" id="pey-codi-expires" <?php echo $left > 0 ? '' : 'hidden'; ?>><?php
					/* translators: %s: hora local de vencimiento. */
					echo esc_html( sprintf( __( 'Vigente hasta las %s', 'pey-codi-gateway' ), wp_date( get_option( 'time_format' ), $expires ) ) );
				?></p>
				<ol class="pey-codi-steps">
					<li><?php esc_html_e( 'Abre la app de tu banco.', 'pey-codi-gateway' ); ?></li>
					<li><?php esc_html_e( 'Entra a CoDi y elige «Escanear».', 'pey-codi-gateway' ); ?></li>
					<li><?php esc_html_e( 'Apunta a este código y confirma el pago.', 'pey-codi-gateway' ); ?></li>
				</ol>
			<?php endif; ?>
			<p id="pey-codi-status" class="pey-codi-status" role="status" aria-live="polite"><?php
				echo $paid ? esc_html__( '¡Pago recibido!', 'pey-codi-gateway' ) : esc_html__( 'Esperando tu pago… esta página se actualiza sola.', 'pey-codi-gateway' );
			?></p>
			<button type="button" class="button pey-codi-renew" id="pey-codi-renew" hidden><?php esc_html_e( 'Generar un QR nuevo', 'pey-codi-gateway' ); ?></button>
			<?php if ( ! $paid && ( $has_img || '' !== $qr ) ) : ?>
				<details class="pey-codi-same-phone" id="pey-codi-same-phone">
					<summary><?php esc_html_e( '¿Pagas desde este cel?', 'pey-codi-gateway' ); ?></summary>
					<p><?php esc_html_e( 'No puedes escanear tu propia pantalla. Guarda la imagen del QR y, en la app de tu banco, entra a CoDi › Escanear › elegir imagen de tu galería (si tu app lo permite).', 'pey-codi-gateway' ); ?></p>
					<?php if ( $has_img ) : ?>
						<p><a class="button" id="pey-codi-download" download="<?php echo esc_attr( 'codi-pedido-' . $order->get_order_number() . '.png' ); ?>"
							href="<?php echo esc_attr( 'data:image/png;base64,' . $img ); ?>"><?php esc_html_e( 'Guardar imagen del QR', 'pey-codi-gateway' ); ?></a></p>
					<?php endif; ?>
					<?php if ( '' !== $qr ) : ?>
						<label for="pey-codi-qr-text"><?php esc_html_e( 'Código CoDi (texto):', 'pey-codi-gateway' ); ?></label>
						<textarea id="pey-codi-qr-text" class="pey-codi-qr-text" rows="3" readonly><?php echo esc_textarea( $qr ); ?></textarea>
						<p><button type="button" class="button" id="pey-codi-copy"><?php esc_html_e( 'Copiar código', 'pey-codi-gateway' ); ?></button></p>
					<?php endif; ?>
				</details>
			<?php endif; ?>
		</section>
		<?php
		if ( $paid ) {
			return;
		}
		wp_enqueue_script( 'pey-codi-status', PEY_CODI_URL . 'assets/js/pey-codi-status.js', array(), PEY_CODI_VERSION, true );
		wp_localize_script(
			'pey-codi-status',
			'PeyCoDi',
			array(
				'ajaxUrl'  => admin_url( 'admin-ajax.php' ),
				'orderId'  => $order->get_id(),
				'key'      => $order->get_order_key(),
				'nonce'    => wp_create_nonce( 'pey_codi_status_' . $order->get_id() ),
				'redirect' => $this->get_return_url( $order ),
				'i18n'     => array(
					'paid'     => __( '¡Pago recibido! Te llevamos a tu pedido…', 'pey-codi-gateway' ),
					'expired'  => __( 'El código QR venció. Genera uno nuevo para pagar.', 'pey-codi-gateway' ),
					'review'   => __( 'Recibimos tu pago después de la vigencia del QR. La tienda revisará tu pedido.', 'pey-codi-gateway' ),
					'error'    => __( 'No pudimos verificar el pago. Recarga la página.', 'pey-codi-gateway' ),
					'renewing' => __( 'Generando un QR nuevo…', 'pey-codi-gateway' ),
					/* translators: %s: minutos:segundos que le quedan al QR. */
					'left'     => __( 'Vence en %s', 'pey-codi-gateway' ),
					'copied'   => __( '¡Copiado!', 'pey-codi-gateway' ),
					'copy'     => __( 'Copiar código', 'pey-codi-gateway' ),
				),
			)
		);
	}

	// ---------------------------------------------------------- AJAX (sondeo).

	/**
	 * Verifica nonce + order key + dueño. Termina con 403 si algo falla.
	 *
	 * @return WC_Order
	 */
	private function authorize_ajax() {
		// phpcs:disable WordPress.Security.NonceVerification.Recommended -- se verifica abajo.
		$order_id = isset( $_REQUEST['order'] ) ? absint( $_REQUEST['order'] ) : 0;
		$key      = isset( $_REQUEST['key'] ) ? sanitize_text_field( wp_unslash( $_REQUEST['key'] ) ) : '';
		$nonce    = isset( $_REQUEST['nonce'] ) ? sanitize_text_field( wp_unslash( $_REQUEST['nonce'] ) ) : '';
		// phpcs:enable
		$order = $order_id ? wc_get_order( $order_id ) : false;
		if ( ! $order || ! wp_verify_nonce( $nonce, 'pey_codi_status_' . $order_id ) || '' === $key
			|| ! hash_equals( $order->get_order_key(), $key ) || self::ID !== $order->get_payment_method() ) {
			wp_send_json( array( 'status' => 'forbidden' ), 403 );
		}
		$owner = (int) $order->get_customer_id();
		if ( $owner && get_current_user_id() !== $owner && ! current_user_can( 'edit_shop_orders' ) ) {
			wp_send_json( array( 'status' => 'forbidden' ), 403 );
		}
		return $order;
	}

	/**
	 * AJAX: estado del pago. Solo el dueño del pedido (order key + nonce) puede consultarlo.
	 */
	public function ajax_status() {
		$order = $this->authorize_ajax();
		wp_send_json( array( 'status' => $this->sync_order( $order ) ) );
	}

	/**
	 * AJAX: genera un QR nuevo cuando el anterior venció (misma referencia → el backend crea otra orden).
	 */
	public function ajax_renew() {
		$order = $this->authorize_ajax();
		if ( $order->is_paid() || 'expired' !== $order->get_meta( self::META_STATE ) || ! $order->needs_payment() ) {
			wp_send_json( array( 'status' => 'not_allowed' ), 409 );
		}
		$r = $this->create_backend_order( $order );
		if ( is_wp_error( $r ) ) {
			wp_send_json( array( 'status' => 'error' ), 502 );
		}
		$order->add_order_note( __( 'El cliente generó un QR CoDi nuevo (el anterior venció).', 'pey-codi-gateway' ) );
		wp_send_json( array( 'status' => 'renewed' ) );
	}

	/**
	 * Consulta el backend y aplica el resultado al pedido (idempotente). Devuelve el estado para el cliente.
	 *
	 * @param WC_Order $order Pedido.
	 * @return string paid|pending|expired|review|error
	 */
	public function sync_order( $order ) {
		if ( $order->is_paid() ) {
			return 'paid';
		}
		$pey_id = (string) $order->get_meta( self::META_ORDER );
		$cents  = self::order_cents( $order );
		if ( ! Pey_CoDi_Logic::valid_backend_order_id( $pey_id ) || null === $cents ) {
			return 'error';
		}
		$throttle = 'pey_codi_poll_' . $order->get_id();
		if ( get_transient( $throttle ) ) {
			$state = (string) $order->get_meta( self::META_STATE );
			return in_array( $state, array( 'expired' ), true ) ? 'expired' : 'pending';
		}
		set_transient( $throttle, 1, self::POLL_THROTTLE );

		$data = $this->call( 'GET', '/orders/' . rawurlencode( $pey_id ) );
		if ( is_wp_error( $data ) ) {
			return 'pending'; // Error transitorio: se reintenta en el siguiente sondeo.
		}
		$status = Pey_CoDi_Logic::evaluate_status( $data, $pey_id, $cents );
		if ( 'invalid' === $status ) {
			$this->log( 'error', sprintf( 'Pedido %d: respuesta inconsistente del backend (no se marcó nada).', $order->get_id() ) );
			return 'error';
		}
		if ( 'paid' === $status || 'paid_late' === $status ) {
			return $this->complete_once( $order, $status, Pey_CoDi_Logic::clean_tracking_key( $data['trackingKey'] ?? '' ) );
		}
		if ( $order->get_meta( self::META_STATE ) !== $status ) {
			$order->update_meta_data( self::META_STATE, $status );
			if ( 'expired' === $status ) {
				$order->add_order_note( __( 'El QR CoDi venció sin pago confirmado.', 'pey-codi-gateway' ) );
			}
			$order->save();
		}
		return $status;
	}

	/**
	 * Marca el pedido pagado una sola vez, aunque lleguen varios sondeos simultáneos.
	 *
	 * @param WC_Order $order    Pedido.
	 * @param string   $status   paid|paid_late.
	 * @param string   $tracking Clave de rastreo SPEI/CoDi.
	 * @return string
	 */
	private function complete_once( $order, $status, $tracking ) {
		$lock = 'pey_codi_lock_' . $order->get_id();
		if ( ! add_option( $lock, time(), '', 'no' ) ) { // INSERT único: solo un proceso gana.
			// Si un proceso murió con el candado tomado, el pedido nunca se marcaría: se recupera tras 2 min.
			if ( ! Pey_CoDi_Logic::lock_is_stale( get_option( $lock ), time() ) ) {
				return 'pending';
			}
			delete_option( $lock );
			if ( ! add_option( $lock, time(), '', 'no' ) ) {
				return 'pending';
			}
		}
		try {
			$order = wc_get_order( $order->get_id() ); // Releer: otro proceso pudo completarlo.
			if ( ! $order || $order->is_paid() || 'paid' === $order->get_meta( self::META_STATE ) || 'paid_late' === $order->get_meta( self::META_STATE ) ) {
				return 'paid';
			}
			$order->update_meta_data( self::META_STATE, $status );
			$order->update_meta_data( self::META_TRACKING, $tracking );
			if ( Pey_CoDi_Logic::payment_needs_review( $status, $order->get_status() ) ) {
				$order->update_status(
					'on-hold',
					'paid_late' === $status
						/* translators: %s: clave de rastreo. */
						? sprintf( __( 'Pago CoDi TARDÍO confirmado por el backend (clave de rastreo: %s) sobre un pedido cancelado. Revisa inventario antes de surtir.', 'pey-codi-gateway' ), $tracking ? $tracking : 'n/d' )
						/* translators: %s: clave de rastreo. */
						: sprintf( __( 'Pago CoDi confirmado por el backend (clave de rastreo: %s) sobre un pedido que ya estaba cancelado. Revisa inventario antes de surtir.', 'pey-codi-gateway' ), $tracking ? $tracking : 'n/d' )
				);
				$order->save();
				return 'review';
			}
			$note = 'paid_late' === $status
				/* translators: %s: clave de rastreo. */
				? __( 'Pago CoDi confirmado después de la vigencia del QR (clave de rastreo: %s).', 'pey-codi-gateway' )
				/* translators: %s: clave de rastreo. */
				: __( 'Pago CoDi confirmado por el backend por el total exacto (clave de rastreo: %s).', 'pey-codi-gateway' );
			$order->add_order_note( sprintf( $note, $tracking ? $tracking : 'n/d' ) );
			$order->payment_complete( $tracking );
			return 'paid';
		} finally {
			delete_option( $lock );
		}
	}
}
