-- Run with psql -XqAt -v ON_ERROR_STOP=1 on an authorized single-organization
-- backup with a read-only account. Only the final JSON belongs in the inbox.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '30s';
SET LOCAL TIME ZONE 'UTC';
WITH org AS (
  SELECT id FROM labs WHERE (SELECT count(*) FROM labs) = 1
), members AS (
  SELECT row_number() OVER (ORDER BY u.user_id) AS n, u.user_id, u.role
  FROM lab_users u JOIN org o ON o.id = u.lab_id
), units AS (
  SELECT row_number() OVER (ORDER BY g.id) AS n, g.id, g.parent_group_id,
         CASE WHEN g.unit_type IN ('department','research_group','core_facility','project_team','committee')
           THEN g.unit_type ELSE 'other' END AS kind
  FROM groups g JOIN org o ON o.id = g.lab_id
), projects_local AS (
  SELECT row_number() OVER (ORDER BY p.id) AS n, p.id, p.parent_project_id,
         p.responsible_unit_id, p.type, p.organization_readable, p.inherit_permissions
  FROM projects p JOIN org o ON o.id = p.lab_id
  WHERE p.deleted_at IS NULL AND p.status = 1
), items AS (
  SELECT p.n AS project, m.n AS assignee,
         CASE WHEN t.status IN ('draft','active','paused','on_hold','review_required','completed','cancelled')
           THEN t.status END AS state,
         CASE WHEN w.kind IN ('requirement','task','bug','milestone') THEN w.kind END AS kind,
         CASE WHEN w.priority IN ('low','normal','high','urgent') THEN w.priority END AS priority,
         date_trunc('minute',t.created_at) AS created, date_trunc('minute',t.updated_at) AS updated,
         w.planned_start, w.planned_end
  FROM research_tasks t JOIN project_work w ON w.task_id = t.id
  JOIN projects_local p ON p.id = t.project_id JOIN org o ON o.id = t.lab_id
  LEFT JOIN members m ON m.user_id = w.assignee_user_id
  WHERE t.archived_at IS NULL
)
SELECT json_build_object(
  'version', 1, 'day', current_date,
  'members', ARRAY(SELECT role FROM members ORDER BY n),
  'units', ARRAY(SELECT json_build_array(parent.n, u.kind)
                 FROM units u LEFT JOIN units parent ON parent.id = u.parent_group_id ORDER BY u.n),
  'unit_members', ARRAY(SELECT json_build_array(g.n, m.n, gu.membership_role = 'manager')
                         FROM group_users gu JOIN members m USING(user_id) JOIN units g ON g.id = gu.group_id),
  'projects', ARRAY(SELECT json_build_array(parent.n, g.n, p.type, p.organization_readable, p.inherit_permissions)
                    FROM projects_local p LEFT JOIN projects_local parent ON parent.id = p.parent_project_id
                    LEFT JOIN units g ON g.id = p.responsible_unit_id ORDER BY p.n),
  'project_members', ARRAY(SELECT json_build_array(p.n, m.n, pu.role)
                          FROM project_users pu JOIN members m USING(user_id) JOIN projects_local p ON p.id = pu.project_id),
  'unit_projects', ARRAY(SELECT json_build_array(g.n, p.n, gp.role)
                        FROM group_projects gp JOIN units g ON g.id = gp.group_id
                        JOIN projects_local p ON p.id = gp.project_id),
  'items', ARRAY(SELECT json_build_array(project, assignee, state, kind, priority, created, updated, planned_start, planned_end)
                FROM items ORDER BY project, created)
) FROM org;
COMMIT;
