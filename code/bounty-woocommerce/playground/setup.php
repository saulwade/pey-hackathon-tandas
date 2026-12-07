<?php
/**
 * Paso runPHP del blueprint: deja la tienda lista (MXN, productos de $1 o menos, pasarela CoDi, página de demo).
 * build_blueprint.py sustituye __API_BASE__, __STORE_ID__ y __STORE_TOKEN__ (valores ya validados).
 */
require_once '/wordpress/wp-load.php';

// Tienda en México, pesos, sin modo "próximamente" ni asistente de bienvenida.
update_option( 'blogname', 'Tienda demo CoDi' );
update_option( 'blogdescription', 'Paga con CoDi desde la app de tu banco' );
update_option( 'woocommerce_currency', 'MXN' );
update_option( 'woocommerce_default_country', 'MX:DF' );
update_option( 'woocommerce_store_address', 'Av. Reforma 1' );
update_option( 'woocommerce_store_city', 'Ciudad de México' );
update_option( 'woocommerce_store_postcode', '06000' );
update_option( 'woocommerce_price_num_decimals', '2' );
update_option( 'woocommerce_coming_soon', 'no' );
update_option( 'woocommerce_onboarding_profile', array( 'skipped' => true ) );
update_option( 'woocommerce_enable_guest_checkout', 'yes' );
update_option( 'woocommerce_allow_tracking', 'no' );
update_option( 'woocommerce_show_marketplace_suggestions', 'no' );
update_option( 'timezone_string', 'America/Mexico_City' );

// Pasarela CoDi (Pey) contra el backend desplegado en AWS.
update_option(
	'woocommerce_pey_codi_settings',
	array(
		'enabled'     => 'yes',
		'title'       => 'Pagar con CoDi',
		'description' => 'Escanea un código QR con la app de tu banco. Sin tarjeta.',
		'api_base'    => '__API_BASE__',
		'store_id'    => '__STORE_ID__',
		'store_token' => '__STORE_TOKEN__',
		'dev_mode'    => 'no',
	)
);

// Productos virtuales (sin envío) de $1 MXN o menos.
$ids = array();
foreach ( array(
	array( 'taza-codi', 'Taza CoDi', '1.00', 'Taza digital de la demo. Cobro real de $1.00 MXN.' ),
	array( 'sticker-tanda-clara', 'Sticker Tanda Clara', '0.50', 'Sticker digital. Cobro real de $0.50 MXN.' ),
	array( 'cafe-de-olla', 'Café de olla (virtual)', '0.10', 'Un cafecito simbólico. Cobro real de $0.10 MXN.' ),
) as $p ) {
	$existing = get_page_by_path( $p[0], OBJECT, 'product' );
	$product  = $existing ? wc_get_product( $existing->ID ) : new WC_Product_Simple();
	$product->set_name( $p[1] );
	$product->set_slug( $p[0] );
	$product->set_regular_price( $p[2] );
	$product->set_virtual( true );
	$product->set_sold_individually( true );
	$product->set_short_description( $p[3] );
	$product->set_status( 'publish' );
	$ids[ $p[0] ] = $product->save();
}

// Enlaces permanentes bonitos.
global $wp_rewrite;
$wp_rewrite->set_permalink_structure( '/%postname%/' );
$wp_rewrite->flush_rules( true );

// Página de inicio de la demo: botones "Comprar" que agregan el producto y llevan directo al pago.
$checkout = wc_get_checkout_url();
$buttons  = '';
foreach ( $ids as $slug => $id ) {
	$product  = wc_get_product( $id );
	$url      = add_query_arg( 'add-to-cart', $id, $checkout );
	$label    = $product->get_name() . ' · $' . $product->get_price() . ' MXN';
	$buttons .= '<!-- wp:button --><div class="wp-block-button"><a class="wp-block-button__link wp-element-button" href="' . esc_url( $url ) . '">'
		. esc_html( 'Comprar ' . $label ) . '</a></div><!-- /wp:button -->';
}
$content = '<!-- wp:heading --><h2 class="wp-block-heading">Paga con CoDi en WooCommerce</h2><!-- /wp:heading -->'
	. '<!-- wp:paragraph --><p>Esta tienda usa el plugin <strong>Pey CoDi Gateway</strong>: el cobro lo crea un backend en AWS (CDK: API Gateway + Lambda en Python + DynamoDB) que habla con Pey. Los cobros son <strong>reales</strong> y de $1 MXN o menos.</p><!-- /wp:paragraph -->'
	. '<!-- wp:list {"ordered":true} --><ol class="wp-block-list"><li>Elige un producto (te lleva directo al pago).</li><li>Escoge <strong>Pagar con CoDi</strong> y realiza el pedido.</li><li>Escanea el QR con la app de tu banco (CoDi › Escanear) y paga.</li><li>La página cambia sola a <strong>¡Pago recibido!</strong></li></ol><!-- /wp:list -->'
	. '<!-- wp:buttons --><div class="wp-block-buttons">' . $buttons . '</div><!-- /wp:buttons -->';
$page = get_page_by_path( 'demo-codi' );
$page_id = wp_insert_post(
	array(
		'ID'           => $page ? $page->ID : 0,
		'post_type'    => 'page',
		'post_status'  => 'publish',
		'post_title'   => 'Demo CoDi',
		'post_name'    => 'demo-codi',
		'post_content' => $content,
	)
);
update_option( 'show_on_front', 'page' );
update_option( 'page_on_front', $page_id );

// Datos de facturación de ejemplo para el administrador (llenan el checkout; no son datos reales).
foreach ( array(
	'billing_first_name' => 'Jurado',
	'billing_last_name'  => 'Demo',
	'billing_email'      => 'jurado@example.com',
	'billing_phone'      => '5500000000',
	'billing_address_1'  => 'Av. Reforma 1',
	'billing_city'       => 'Ciudad de México',
	'billing_state'      => 'DF',
	'billing_postcode'   => '06000',
	'billing_country'    => 'MX',
) as $k => $v ) {
	update_user_meta( 1, $k, $v );
}
