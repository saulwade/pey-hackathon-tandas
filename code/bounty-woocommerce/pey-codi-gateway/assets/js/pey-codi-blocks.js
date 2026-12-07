/* Registro de "CoDi (Pey)" en el checkout de bloques (sin compilación). */
( function () {
	var registry = window.wc && window.wc.wcBlocksRegistry;
	var settings = window.wc && window.wc.wcSettings;
	if ( ! registry || ! settings || ! window.wp || ! window.wp.element ) {
		return;
	}
	var el = window.wp.element.createElement;
	var decode = ( window.wp.htmlEntities && window.wp.htmlEntities.decodeEntities ) || function ( s ) { return s; };
	var data = settings.getSetting( 'pey_codi_data', {} );
	var title = decode( data.title || 'Pagar con CoDi' );
	var Content = function () {
		return el( 'p', null, decode( data.description || '' ) );
	};
	registry.registerPaymentMethod( {
		name: 'pey_codi',
		label: el( 'span', null, title ),
		ariaLabel: title,
		content: el( Content ),
		edit: el( Content ),
		canMakePayment: function () { return true; },
		supports: { features: data.supports || [ 'products' ] }
	} );
} )();
