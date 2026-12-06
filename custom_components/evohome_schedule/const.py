"""Constants."""

DOMAIN = "evohome_schedule"
CONF_LOCATION_ID = "location_id"

# The built-in evohome integration, whose entities are used to pick a zone.
EVOHOME_DOMAIN = "evohome"

STORAGE_VERSION = 1
BACKUP_FOLDER = "evohome_schedule"

# A gateway handles one task at a time; a task usually takes a few seconds.
WRITE_TIMEOUT = 60

SERVICE_GET = "get_schedule"
SERVICE_SET = "set_schedule"
SERVICE_BACKUP = "backup_schedules"
SERVICE_RESTORE = "restore_schedules"

ATTR_ZONE = "zone"
ATTR_SCHEDULE = "schedule"
ATTR_VALIDATE_ONLY = "validate_only"
ATTR_FILE = "file"
