"""Add audit logging and versioning to parameter registry

Revision ID: 001
Revises: 
Create Date: 2024-01-15

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create parameter_versions table for audit trail
    op.create_table('parameter_versions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('param_id', sa.String(50), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('changes', sa.JSON(), nullable=False),
        sa.Column('changed_by', sa.String(100), nullable=True),
        sa.Column('changed_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Add indexes for performance
    op.create_index('idx_param_versions_param_id', 'parameter_versions', ['param_id'])
    op.create_index('idx_param_versions_changed_at', 'parameter_versions', ['changed_at'])
    
    # Add audit columns to existing parameters table
    op.add_column('parameters', sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column('parameters', sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column('parameters', sa.Column('created_by', sa.String(100), nullable=True))
    
    # Create job_audit_log for orchestrator
    op.create_table('job_audit_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('job_id', sa.String(50), nullable=False),
        sa.Column('action', sa.String(50), nullable=False),
        sa.Column('previous_state', sa.JSON(), nullable=True),
        sa.Column('new_state', sa.JSON(), nullable=True),
        sa.Column('actor', sa.String(100), nullable=True),
        sa.Column('timestamp', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_job_audit_job_id', 'job_audit_log', ['job_id'])


def downgrade() -> None:
    op.drop_index('idx_job_audit_job_id', table_name='job_audit_log')
    op.drop_table('job_audit_log')
    
    op.drop_index('idx_param_versions_changed_at', table_name='parameter_versions')
    op.drop_index('idx_param_versions_param_id', table_name='parameter_versions')
    op.drop_table('parameter_versions')
    
    op.drop_column('parameters', 'created_by')
    op.drop_column('parameters', 'updated_at')
    op.drop_column('parameters', 'created_at')
