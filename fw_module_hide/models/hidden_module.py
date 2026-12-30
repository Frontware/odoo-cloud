# -*- coding: utf-8 -*-
from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import AccessError

class fwmh_hidden_module(models.Model):
    _name='fwmh_security_module'
    _description = 'security module'

    module_id = fields.Many2one('ir.module.module',string='Module')
    disabled = fields.Boolean('disabled')

    @api.model
    def add_rule(self, module_id, disabled):
        r = self.sudo().create({
            'module_id': module_id,
            'disabled': disabled,
        })
        return r.ids

class fwmh_ir_module_module(models.Model):
    _inherit = 'ir.module.module'

    fwmh_is_hidden = fields.Boolean(compute='_compute_fwmh_is_hidden')

    @api.depends()
    def _compute_fwmh_is_hidden(self):
        hidden_ids = set(self._fwmh_hidden_module_ids())
        for module in self:
            module.fwmh_is_hidden = module.id in hidden_ids

    def _fwmh_hidden_module_ids(self):
        return self.env['fwmh_security_module'].sudo().search([('disabled', '=', True)]).mapped('module_id').ids

    def _fwmh_current_module_id(self):
        ctx = self.env.context or {}
        params = ctx.get('params') or {}
        module_id = params.get('resId')
        if not module_id:
            for entry in reversed(params.get('actionStack') or []):
                if entry.get('model') == 'ir.module.module' and entry.get('resId'):
                    module_id = entry['resId']
                    break
        if not module_id:
            module_id = ctx.get('active_id')
        try:
            return int(module_id) if module_id else False
        except (TypeError, ValueError):
            return False

    def _fwmh_is_ui_module_context(self):
        ctx = self.env.context or {}
        params = ctx.get('params') or {}
        return (
            ctx.get('active_model') == 'ir.module.module'
            or params.get('model') == 'ir.module.module'
            or params.get('action') == 'apps'
        )

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        result = super().get_view(view_id=view_id, view_type=view_type, **options)
        if view_type == 'form':
            arch = etree.fromstring(result['arch'])
            if not arch.xpath(".//field[@name='fwmh_is_hidden']"):
                etree.SubElement(arch, 'field', {'name': 'fwmh_is_hidden', 'invisible': '1'})
            for node in arch.xpath(
                "//button[@name='button_immediate_upgrade' or @name='button_uninstall_wizard']"
            ):
                invisible = node.get('invisible')
                node.set(
                    'invisible',
                    f"({invisible}) or fwmh_is_hidden" if invisible else "fwmh_is_hidden",
                )
            result['arch'] = etree.tostring(arch, encoding='unicode')
            models = dict(result.get('models') or {})
            module_fields = tuple(models.get('ir.module.module', ()))
            if 'fwmh_is_hidden' not in module_fields:
                models['ir.module.module'] = module_fields + ('fwmh_is_hidden',)
            result['models'] = models
        return result

    @api.model
    @api.readonly
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        hidden_ids = self._fwmh_hidden_module_ids()
        if hidden_ids:
            domain = [('id', 'not in', hidden_ids)] + list(domain or [])
        return super().web_search_read(
            domain, specification, offset=offset, limit=limit,
            order=order, count_limit=count_limit,
        )

    @api.model
    @api.readonly
    def web_read_group(self, domain, fields, groupby, limit=None, offset=0, orderby=False, lazy=True):
        hidden_ids = self._fwmh_hidden_module_ids()
        if hidden_ids:
            domain = [('id', 'not in', hidden_ids)] + list(domain or [])
        return super().web_read_group(
            domain, fields, groupby, limit=limit, offset=offset,
            orderby=orderby, lazy=lazy,
        )

    def _fwmh_check_not_hidden(self):
        hidden_ids = self._fwmh_hidden_module_ids()
        if any(module_id in hidden_ids for module_id in self.ids):
            raise AccessError(_("This module is hidden and cannot be modified."))

    def button_immediate_upgrade(self):
        self._fwmh_check_not_hidden()
        return super().button_immediate_upgrade()

    def button_uninstall_wizard(self):
        self._fwmh_check_not_hidden()
        return super().button_uninstall_wizard()

    def button_uninstall(self):
        self._fwmh_check_not_hidden()
        return super().button_uninstall()

    def button_immediate_uninstall(self):
        self._fwmh_check_not_hidden()
        return super().button_immediate_uninstall()

    def read(self, fields=None, load='_classic_read'):
        if self._fwmh_is_ui_module_context():
            hideapps = self._fwmh_hidden_module_ids()
            module_id = self._fwmh_current_module_id()
            if module_id and module_id in hideapps:
                return {}

        r = super().read(fields=fields, load=load)
        return r
