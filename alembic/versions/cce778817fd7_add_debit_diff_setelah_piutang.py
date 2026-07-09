"""add debit_diff_setelah_piutang

Revision ID: cce778817fd7
Revises: 7e5cc219a6f0
Create Date: 2026-07-08 08:17:30.134174

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cce778817fd7'
down_revision: Union[str, None] = '7e5cc219a6f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # server_default='0' penting supaya baris lama yang sudah ada di tabel
    # validation_results (mis. sesi #1-#9 yang sudah VALIDATED) tetap punya
    # nilai valid untuk kolom baru ini, bukan NULL.
    op.add_column(
        'validation_results',
        sa.Column('debit_diff_setelah_piutang', sa.Integer(), nullable=False, server_default='0'),
    )


def downgrade() -> None:
    op.drop_column('validation_results', 'debit_diff_setelah_piutang')