/** @odoo-module **/

import { ProductCatalogOrderLine } from "@product/product_catalog/order_line/order_line";
import { patch } from "@web/core/utils/patch";

// Whoever does not read what an enrollment costs gets a catalog without currency
// (sale.order._get_action_add_from_catalog_extra_context), and without prices.
patch(ProductCatalogOrderLine.prototype, {
    get showPrice() {
        return super.showPrice && (this.env.orderResModel !== "sale.order" || Boolean(this.env.currencyId));
    },
});
