# -*- coding: utf-8 -*-
from odoo import models, fields, api, _

class fwmh_hidden_module(models.Model):
    _name='fwmh_security_module'
    _description = 'security module'

    module_id = fields.Many2one('ir.module.module',string='Module')
    disabled = fields.Boolean('disabled')

    def add_rule(self, module_id, disabled):
        self.sudo().create({
            'module_id': module_id,
            'disabled': disabled,
        })

class fwmh_ir_module_module(models.Model):
    _inherit = 'ir.module.module'

    def search_fetch(self, domain, field_names, offset=0, limit=None, order=None):
        hideapps = self.env['fwmh_security_module'].sudo().search([('disabled','=',True)]).mapped('module_id').ids
        newdomain = []
        if hideapps: newdomain.append(('id','not in', hideapps))
        return super().search_fetch(newdomain + domain , field_names, offset=offset, limit=limit,order=order)

    def read(self, fields=None, load='_classic_read'):
        ctx = self.env.context or {}
        if ctx.get('active_model') == 'ir.module.module' or (ctx.get('params',{}).get('action') == 'apps' and ctx.get('params',{}).get('resId')):
            hideapps = self.env['fwmh_security_module'].sudo().search([('disabled','=',True)]).mapped('module_id').ids
            if (ctx.get('active_id') in hideapps) or (ctx.get('params',{}).get('resId') in hideapps):
               return {}

        r = super().read(fields=fields, load=load)
        return r
