# The COPYRIGHT file at the top level of this repository contains the full
# copyright notices and license terms.
from sql import Null

from trytond.pool import PoolMeta, Pool
from trytond.pyson import Eval
from trytond.model import fields
from trytond.transaction import Transaction
from trytond.modules.asset.asset import AssetAssignmentMixin

__all__ = ['Asset', 'AssetOwner']


class AssetOwner(AssetAssignmentMixin):
    'Asset Owner'
    __name__ = 'asset.owner'
    asset = fields.Many2One('asset', "Asset", required=True,
        ondelete='CASCADE')
    owner = fields.Many2One('party.party', "Owner", required=True,
        context={
            'company': Eval('company', None),
            },
        depends=['company'])
    contact = fields.Many2One('party.party', "Contact",
        context={
            'company': Eval('company', None),
            },
        depends=['company'])
    owner_reference = fields.Char("Owner Reference")
    company = fields.Function(fields.Many2One('company.company', "Company"),
        'on_change_with_company', searcher='search_company')

    @fields.depends('asset', '_parent_asset.company')
    def on_change_with_company(self, name=None):
        if self.asset and self.asset.company:
            return self.asset.company.id

    @classmethod
    def search_company(cls, name, clause):
        return [('asset.company' + clause[0].lstrip(name),)
            + tuple(clause[1:])]

    def get_rec_name(self, name):
        parts = []
        if self.owner:
            parts.append(self.owner.rec_name)
        if self.from_date is not None:
            parts.append(str(self.from_date))
        return ' — '.join(parts) or super().get_rec_name(name)

    @classmethod
    def search_rec_name(cls, name, clause):
        return [('owner.rec_name', *clause[1:])]


class Asset(metaclass=PoolMeta):
    __name__ = 'asset'

    owners = fields.One2Many('asset.owner', 'asset', "Owners")
    current_asset_owner = fields.Function(fields.Many2One('asset.owner',
        "Current Asset Owner"), 'get_current_owner',
        searcher='search_current_owner')
    current_owner = fields.Function(fields.Many2One('party.party',
        "Current Owner",
        context={
            'company': Eval('company', None),
            },
        depends=['company']),
        'get_current_owner', searcher='search_current_owner')
    current_owner_contact = fields.Function(fields.Many2One('party.party',
        "Current Owner Contact",
        context={
            'company': Eval('company', None),
            },
        depends=['company']), 'get_current_owner')

    @classmethod
    def __register__(cls, module_name):
        pool = Pool()
        AssetOwner = pool.get('asset.owner')

        table = cls.__table__()
        asset_owner_table = AssetOwner.__table__()

        cursor = Transaction().connection.cursor()
        handler = cls.__table_handler__(module_name)
        owner_exist = handler.column_exist('owner')
        contact_exist = handler.column_exist('contact')
        owner_reference_exist = handler.column_exist('owner_reference')

        super(Asset, cls).__register__(module_name)

        pool = Pool()
        Date = pool.get('ir.date')
        today = Date.today()
        handler = cls.__table_handler__(module_name)
        # Migration: owner Many2One replaced by One2Many
        if owner_exist and asset_owner_table:
            assert contact_exist and owner_reference_exist
            cursor.execute(*table.select(
                    table.id,
                    table.owner,
                    table.contact,
                    table.owner_reference,
                    where=table.owner != Null))
            for asset_id, owner_id, contact_id, owner_reference \
                    in cursor.fetchall():
                cursor.execute(*asset_owner_table.insert([
                        asset_owner_table.asset,
                        asset_owner_table.owner,
                        asset_owner_table.contact,
                        asset_owner_table.owner_reference,
                        asset_owner_table.from_date,
                        ],
                    [[
                            asset_id,
                            owner_id,
                            contact_id if contact_id else Null,
                            owner_reference if owner_reference else Null,
                            today
                            ]]))

            handler.drop_column('owner')
            handler.drop_column('contact')
            handler.drop_column('owner_reference')

    @classmethod
    def get_current_owner(cls, assets, names):
        pool = Pool()
        AssetOwner = pool.get('asset.owner')
        assigments = cls.get_current_values(assets, AssetOwner)
        result = {}
        for name in names:
            result[name] = dict((i.id, None) for i in assets)

        for asset, assigment_id in assigments.items():
            if not assigment_id:
                continue
            with Transaction().set_context(active_test=False):
                assigment = AssetOwner(assigment_id)
            if 'current_owner' in names:
                result['current_owner'][asset] = (assigment.owner.id
                    if assigment.owner else None)
            if 'current_owner_contact' in names:
                result['current_owner_contact'][asset] = (assigment.contact.id
                    if assigment.contact else None)
            if 'current_asset_owner' in names:
                result['current_asset_owner'][asset] = (assigment.id)

        return result

    @classmethod
    def search_current_owner(cls, name, clause):
        pool = Pool()
        AssetOwner = pool.get('asset.owner')
        owners = AssetOwner.search(
            [tuple(('owner',)) + tuple(clause[1:])])

        return [('id', 'in', [x.asset.id for x in owners])]
