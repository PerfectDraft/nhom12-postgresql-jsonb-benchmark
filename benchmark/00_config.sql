-- Cấu hình cố định PostgreSQL 18 cho benchmark JSONB
-- Phù hợp máy RAM 16 GB (trống ~5 GB lúc đo)
ALTER SYSTEM SET shared_buffers = '1GB';
ALTER SYSTEM SET work_mem = '64MB';
ALTER SYSTEM SET maintenance_work_mem = '512MB';
ALTER SYSTEM SET effective_cache_size = '4GB';
ALTER SYSTEM SET max_parallel_workers_per_gather = 0;
ALTER SYSTEM SET max_parallel_maintenance_workers = 0;
ALTER SYSTEM SET jit = 'off';

SELECT pg_reload_conf();

SELECT version();
SHOW shared_buffers;
SHOW work_mem;
SHOW maintenance_work_mem;
SHOW effective_cache_size;
SHOW max_parallel_workers_per_gather;
SHOW max_parallel_maintenance_workers;
SHOW jit;
