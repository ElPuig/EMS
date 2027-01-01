[Català](../../ca/admin/database-jit.md) | [Castellano](../../es/admin/database-jit.md) | [English](database-jit.md)

---

# Database speed: the JIT setting

PostgreSQL, the database EMS runs on, has a feature called **JIT** that prepares the heaviest queries before running them. With several courses of data it makes EMS slower instead of faster: a teacher's roll call History can take half a second instead of a few hundredths. That is why EMS turns it off **by itself**, and only for its own database: other programs on the same server don't notice.

**Role needed:** access to the server's command line. There is nothing to do in EMS.

---

## When it is done

Each time EMS starts, it checks the setting and turns JIT off if nobody has chosen anything. This covers a new installation, an update and a restored backup.

---

## How to check it

On the server (`ems` is the name of the database):

```
sudo -u odoo psql -d ems -c "SHOW jit"
```

The answer must be `off`.

If it is `on`, look for "JIT could not be turned off" in the Odoo log: the database user has no permission to change it. The message includes the exact command to run as the PostgreSQL administrator (`sudo -u postgres psql`). Restart Odoo afterwards.

---

## How to undo it

To turn JIT back on and have EMS **respect it**:

```
sudo -u odoo psql -d ems -c "ALTER DATABASE ems SET jit = on"
```

To go back to EMS's choice:

```
sudo -u odoo psql -d ems -c "ALTER DATABASE ems RESET jit"
```

Restart Odoo after either of them: the setting only reaches new connections. After `RESET`, EMS turns JIT off again when it starts, so `RESET` is not the way to leave it on.

This setting is not part of the backups: if you had turned JIT back on, do it again after restoring one.

---

[← Back to index](index.md)
