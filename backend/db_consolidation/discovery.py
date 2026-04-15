"""
Database Discovery Service implementation.

This module provides functionality to scan filesystem for SQLite databases
and extract metadata from them.
"""

import os
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import List, Optional
import logging

from .models import (
    DatabaseInfo, TableInfo, ColumnInfo, DatabaseDiscoveryService
)

logger = logging.getLogger(__name__)


class SQLiteDatabaseDiscoveryService(DatabaseDiscoveryService):
    """
    Concrete implementation of database discovery for SQLite databases.
    """
    
    def __init__(self):
        """Initialize the discovery service."""
        self.supported_extensions = {'.db', '.sqlite', '.sqlite3'}
    
    def scan_for_databases(self, root_path: str) -> List[DatabaseInfo]:
        """
        Scan directory structure for SQLite database files.
        
        Args:
            root_path: Root directory to scan recursively
            
        Returns:
            List of DatabaseInfo objects for discovered databases
        """
        databases = []
        root = Path(root_path)
        
        if not root.exists():
            logger.warning(f"Root path does not exist: {root_path}")
            return databases
        
        logger.info(f"Scanning for databases in: {root_path}")
        
        # Recursively find all database files
        for file_path in root.rglob("*"):
            if file_path.is_file() and file_path.suffix.lower() in self.supported_extensions:
                logger.debug(f"Found potential database file: {file_path}")
                
                if self.validate_database_accessibility(str(file_path)):
                    try:
                        db_info = self.get_database_metadata(str(file_path))
                        databases.append(db_info)
                        logger.info(f"Successfully processed database: {file_path}")
                    except Exception as e:
                        logger.error(f"Failed to process database {file_path}: {e}")
                else:
                    logger.warning(f"Database file not accessible: {file_path}")
        
        logger.info(f"Discovered {len(databases)} databases")
        return databases
    
    def validate_database_accessibility(self, db_path: str) -> bool:
        """
        Check if database file is accessible and valid SQLite database.
        
        Args:
            db_path: Path to database file
            
        Returns:
            True if database is accessible and valid, False otherwise
        """
        try:
            if not os.path.exists(db_path):
                return False
            
            if not os.access(db_path, os.R_OK):
                logger.warning(f"No read permission for database: {db_path}")
                return False
            
            # Try to connect and verify it's a valid SQLite database
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Test basic SQLite functionality
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            cursor.fetchall()
            
            # Check if database is not corrupted
            cursor.execute("PRAGMA integrity_check")
            integrity_result = cursor.fetchone()
            
            conn.close()
            
            # SQLite returns 'ok' for healthy databases
            return integrity_result and integrity_result[0].lower() == 'ok'
            
        except sqlite3.DatabaseError as e:
            logger.debug(f"Database validation failed for {db_path}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error validating database {db_path}: {e}")
            return False
    
    def get_database_metadata(self, db_path: str) -> DatabaseInfo:
        """
        Extract comprehensive metadata from a database file.
        
        Args:
            db_path: Path to database file
            
        Returns:
            DatabaseInfo object with complete metadata
            
        Raises:
            sqlite3.Error: If database cannot be accessed
            OSError: If file system operations fail
        """
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        try:
            # Get file metadata
            stat_info = os.stat(db_path)
            size_bytes = stat_info.st_size
            last_modified = datetime.fromtimestamp(stat_info.st_mtime)
            
            # Get SQLite version
            cursor.execute("SELECT sqlite_version()")
            sqlite_version = cursor.fetchone()[0]
            
            # Get all tables (excluding system tables)
            cursor.execute("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
                ORDER BY name
            """)
            table_names = [row[0] for row in cursor.fetchall()]
            
            tables = []
            for table_name in table_names:
                table_info = self._extract_table_metadata(cursor, table_name)
                tables.append(table_info)
            
            return DatabaseInfo(
                path=db_path,
                size_bytes=size_bytes,
                tables=tables,
                last_modified=last_modified,
                is_accessible=True,
                sqlite_version=sqlite_version
            )
        
        finally:
            conn.close()
    
    def _extract_table_metadata(self, cursor: sqlite3.Cursor, table_name: str) -> TableInfo:
        """
        Extract metadata for a specific table.
        
        Args:
            cursor: Database cursor
            table_name: Name of table to analyze
            
        Returns:
            TableInfo object with table metadata
        """
        # Get table schema information
        cursor.execute(f"PRAGMA table_info([{table_name}])")
        columns_info = cursor.fetchall()
        
        schema = []
        for col_info in columns_info:
            # col_info format: (cid, name, type, notnull, dflt_value, pk)
            col = ColumnInfo(
                name=col_info[1],
                type=col_info[2],
                is_nullable=not bool(col_info[3]),
                default_value=col_info[4],
                is_primary_key=bool(col_info[5])
            )
            schema.append(col)
        
        # Get foreign key information
        cursor.execute(f"PRAGMA foreign_key_list([{table_name}])")
        fk_info = cursor.fetchall()
        
        foreign_keys = []
        for fk in fk_info:
            # fk format: (id, seq, table, from, to, on_update, on_delete, match)
            foreign_keys.append({
                'from_column': fk[3],
                'to_table': fk[2],
                'to_column': fk[4],
                'on_update': fk[5],
                'on_delete': fk[6]
            })
        
        # Update schema with foreign key information
        for col in schema:
            for fk in foreign_keys:
                if col.name == fk['from_column']:
                    col.is_foreign_key = True
                    col.foreign_table = fk['to_table']
                    col.foreign_column = fk['to_column']
                    break
        
        # Get row count
        cursor.execute(f"SELECT COUNT(*) FROM [{table_name}]")
        row_count = cursor.fetchone()[0]
        
        return TableInfo(
            name=table_name,
            row_count=row_count,
            schema=schema,
            foreign_keys=foreign_keys
        )
    
    def get_database_summary(self, databases: List[DatabaseInfo]) -> dict:
        """
        Generate a summary of discovered databases.
        
        Args:
            databases: List of discovered databases
            
        Returns:
            Dictionary with summary statistics
        """
        if not databases:
            return {
                'total_databases': 0,
                'total_size_bytes': 0,
                'total_tables': 0,
                'total_rows': 0,
                'unique_table_names': set(),
                'databases_by_size': []
            }
        
        total_size = sum(db.size_bytes for db in databases)
        total_tables = sum(len(db.tables) for db in databases)
        total_rows = sum(db.get_total_rows() for db in databases)
        
        # Collect unique table names across all databases
        unique_table_names = set()
        for db in databases:
            for table in db.tables:
                unique_table_names.add(table.name)
        
        # Sort databases by size
        databases_by_size = sorted(databases, key=lambda db: db.size_bytes, reverse=True)
        
        return {
            'total_databases': len(databases),
            'total_size_bytes': total_size,
            'total_tables': total_tables,
            'total_rows': total_rows,
            'unique_table_names': unique_table_names,
            'databases_by_size': [(db.path, db.size_bytes) for db in databases_by_size],
            'average_size_bytes': total_size // len(databases) if databases else 0,
            'largest_database': databases_by_size[0].path if databases_by_size else None,
            'smallest_database': databases_by_size[-1].path if databases_by_size else None
        }


def create_discovery_service() -> DatabaseDiscoveryService:
    """
    Factory function to create a database discovery service.
    
    Returns:
        Configured DatabaseDiscoveryService instance
    """
    return SQLiteDatabaseDiscoveryService()