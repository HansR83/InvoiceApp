"""Journal entries (double entry) and purchase invoices.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('journal_entries',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('number', sa.String(length=30), nullable=False),
    sa.Column('journal', sa.Enum('sales', 'purchase', 'bank', 'cash', 'memorial', 'opening', 'closing', name='journal'), nullable=False),
    sa.Column('entry_date', sa.Date(), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('source_type', sa.String(length=30), nullable=True),
    sa.Column('source_id', sa.Integer(), nullable=True),
    sa.Column('relation_id', sa.Integer(), nullable=True),
    sa.Column('reverses_entry_id', sa.Integer(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_journal_entries_created_by_users')),
    sa.ForeignKeyConstraint(['relation_id'], ['relations.id'], name=op.f('fk_journal_entries_relation_id_relations')),
    sa.ForeignKeyConstraint(['reverses_entry_id'], ['journal_entries.id'], name=op.f('fk_journal_entries_reverses_entry_id_journal_entries')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_journal_entries')),
    sa.UniqueConstraint('number', name=op.f('uq_journal_entries_number'))
    )
    op.create_index(op.f('ix_journal_entries_entry_date'), 'journal_entries', ['entry_date'], unique=False)
    op.create_index(op.f('ix_journal_entries_journal'), 'journal_entries', ['journal'], unique=False)
    op.create_index(op.f('ix_journal_entries_relation_id'), 'journal_entries', ['relation_id'], unique=False)
    op.create_table('journal_lines',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entry_id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('debit', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('credit', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('vat_code', sa.String(length=20), nullable=True),
    sa.Column('relation_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('debit >= 0 AND credit >= 0 AND (debit = 0 OR credit = 0) AND debit + credit > 0', name=op.f('ck_journal_lines_one_side')),
    sa.ForeignKeyConstraint(['account_id'], ['ledger_accounts.id'], name=op.f('fk_journal_lines_account_id_ledger_accounts')),
    sa.ForeignKeyConstraint(['entry_id'], ['journal_entries.id'], name=op.f('fk_journal_lines_entry_id_journal_entries')),
    sa.ForeignKeyConstraint(['relation_id'], ['relations.id'], name=op.f('fk_journal_lines_relation_id_relations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_journal_lines'))
    )
    op.create_index(op.f('ix_journal_lines_account_id'), 'journal_lines', ['account_id'], unique=False)
    op.create_index(op.f('ix_journal_lines_entry_id'), 'journal_lines', ['entry_id'], unique=False)
    op.create_table('purchase_invoices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('concept', 'open', 'partially_paid', 'paid', name='purchase_status'), nullable=False),
    sa.Column('relation_id', sa.Integer(), nullable=False),
    sa.Column('supplier_invoice_number', sa.String(length=60), nullable=False),
    sa.Column('invoice_date', sa.Date(), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('total_net', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('total_vat', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('total_reverse_vat', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('total_gross', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('amount_paid', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=True),
    sa.Column('booked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_purchase_invoices_created_by_users')),
    sa.ForeignKeyConstraint(['document_id'], ['stored_documents.id'], name=op.f('fk_purchase_invoices_document_id_stored_documents')),
    sa.ForeignKeyConstraint(['relation_id'], ['relations.id'], name=op.f('fk_purchase_invoices_relation_id_relations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_invoices')),
    sa.UniqueConstraint('relation_id', 'supplier_invoice_number', name='uq_purchase_supplier_number')
    )
    op.create_index(op.f('ix_purchase_invoices_invoice_date'), 'purchase_invoices', ['invoice_date'], unique=False)
    op.create_index(op.f('ix_purchase_invoices_relation_id'), 'purchase_invoices', ['relation_id'], unique=False)
    op.create_table('purchase_invoice_lines',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('net_amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('vat_code', sa.String(length=20), nullable=False),
    sa.Column('reverse_rate_code', sa.String(length=20), nullable=True),
    sa.Column('vat_percentage', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('vat_amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('vat_override', sa.Boolean(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=14, scale=3), nullable=True),
    sa.ForeignKeyConstraint(['account_id'], ['ledger_accounts.id'], name=op.f('fk_purchase_invoice_lines_account_id_ledger_accounts')),
    sa.ForeignKeyConstraint(['invoice_id'], ['purchase_invoices.id'], name=op.f('fk_purchase_invoice_lines_invoice_id_purchase_invoices'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], name=op.f('fk_purchase_invoice_lines_item_id_items')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_invoice_lines'))
    )
    op.create_index(op.f('ix_purchase_invoice_lines_invoice_id'), 'purchase_invoice_lines', ['invoice_id'], unique=False)
    op.create_table('purchase_payments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=False),
    sa.Column('payment_date', sa.Date(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('method', postgresql.ENUM('bank', 'cash', 'card', 'other', name='payment_method', create_type=False), nullable=False),
    sa.Column('reference', sa.String(length=200), nullable=False),
    sa.Column('reverses_payment_id', sa.Integer(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_purchase_payments_created_by_users')),
    sa.ForeignKeyConstraint(['invoice_id'], ['purchase_invoices.id'], name=op.f('fk_purchase_payments_invoice_id_purchase_invoices')),
    sa.ForeignKeyConstraint(['reverses_payment_id'], ['purchase_payments.id'], name=op.f('fk_purchase_payments_reverses_payment_id_purchase_payments')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_payments'))
    )
    op.create_index(op.f('ix_purchase_payments_invoice_id'), 'purchase_payments', ['invoice_id'], unique=False)

    # ---- Integrity enforced by the database ------------------------------------
    # Journal entries and their lines are never changed or deleted (corrections are reversing entries).
    for table in ("journal_entries", "journal_lines", "purchase_payments"):
        op.execute(f"""
            CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """)
    # Every entry must balance (debit = credit) and have at least two lines; checked at commit.
    op.execute("""
        CREATE OR REPLACE FUNCTION journal_entry_balanced() RETURNS trigger AS $$
        DECLARE
            eid integer;
            d numeric; c numeric; n integer;
        BEGIN
            IF TG_TABLE_NAME = 'journal_entries' THEN
                eid := NEW.id;
            ELSE
                eid := NEW.entry_id;
            END IF;
            SELECT coalesce(sum(debit), 0), coalesce(sum(credit), 0), count(*) INTO d, c, n
              FROM journal_lines WHERE entry_id = eid;
            IF n < 2 OR d <> c THEN
                RAISE EXCEPTION 'Journal entry % is not balanced (debit %, credit %, % lines)', eid, d, c, n;
            END IF;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in ("journal_entries", "journal_lines"):
        op.execute(f"""
            CREATE CONSTRAINT TRIGGER {table}_balanced AFTER INSERT ON {table}
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION journal_entry_balanced();
        """)
    op.execute("""
        CREATE OR REPLACE FUNCTION purchase_invoice_guard() RETURNS trigger AS $$
        DECLARE
            mutable text[] := ARRAY['status', 'amount_paid', 'updated_at'];
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status <> 'concept' THEN
                    RAISE EXCEPTION 'A booked purchase invoice can never be deleted (bewaarplicht)';
                END IF;
                RETURN OLD;
            END IF;
            IF OLD.status <> 'concept' THEN
                -- The original document may be attached later, but never replaced.
                IF OLD.document_id IS NULL THEN
                    mutable := array_append(mutable, 'document_id');
                END IF;
                IF NEW.status = 'concept' THEN
                    RAISE EXCEPTION 'A booked purchase invoice cannot return to concept';
                END IF;
                IF (to_jsonb(NEW) - mutable) IS DISTINCT FROM (to_jsonb(OLD) - mutable) THEN
                    RAISE EXCEPTION 'A booked purchase invoice is immutable';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER purchase_invoices_guard BEFORE UPDATE OR DELETE ON purchase_invoices
        FOR EACH ROW EXECUTE FUNCTION purchase_invoice_guard();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION purchase_invoice_line_guard() RETURNS trigger AS $$
        DECLARE
            inv_status text;
        BEGIN
            SELECT status INTO inv_status FROM purchase_invoices
             WHERE id = CASE WHEN TG_OP = 'INSERT' THEN NEW.invoice_id ELSE OLD.invoice_id END;
            IF inv_status IS NOT NULL AND inv_status <> 'concept' THEN
                RAISE EXCEPTION 'Lines of a booked purchase invoice are immutable';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER purchase_invoice_lines_guard BEFORE INSERT OR UPDATE OR DELETE ON purchase_invoice_lines
        FOR EACH ROW EXECUTE FUNCTION purchase_invoice_line_guard();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS purchase_invoice_lines_guard ON purchase_invoice_lines")
    op.execute("DROP TRIGGER IF EXISTS purchase_invoices_guard ON purchase_invoices")
    for table in ("journal_entries", "journal_lines"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_balanced ON {table}")
    for table in ("journal_entries", "journal_lines", "purchase_payments"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS purchase_invoice_line_guard()")
    op.execute("DROP FUNCTION IF EXISTS purchase_invoice_guard()")
    op.execute("DROP FUNCTION IF EXISTS journal_entry_balanced()")
    op.drop_index(op.f('ix_purchase_payments_invoice_id'), table_name='purchase_payments')
    op.drop_table('purchase_payments')
    op.drop_index(op.f('ix_purchase_invoice_lines_invoice_id'), table_name='purchase_invoice_lines')
    op.drop_table('purchase_invoice_lines')
    op.drop_index(op.f('ix_purchase_invoices_relation_id'), table_name='purchase_invoices')
    op.drop_index(op.f('ix_purchase_invoices_invoice_date'), table_name='purchase_invoices')
    op.drop_table('purchase_invoices')
    op.drop_index(op.f('ix_journal_lines_entry_id'), table_name='journal_lines')
    op.drop_index(op.f('ix_journal_lines_account_id'), table_name='journal_lines')
    op.drop_table('journal_lines')
    op.drop_index(op.f('ix_journal_entries_relation_id'), table_name='journal_entries')
    op.drop_index(op.f('ix_journal_entries_journal'), table_name='journal_entries')
    op.drop_index(op.f('ix_journal_entries_entry_date'), table_name='journal_entries')
    op.drop_table('journal_entries')
    sa.Enum(name='purchase_status').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='journal').drop(op.get_bind(), checkfirst=True)
