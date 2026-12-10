SVXLINK BOOTSTRAP — REFLECTOR DASHBOARD FIX Installation, testing and
recovery guide For the original SVXLink Bootstrap dashboard layout

PURPOSE

This guide explains why the reflector indicator can become incorrect and
how to install the persistent state and red/green display correction.
Follow the steps in order. The full dashboard backup is made first.

IMPORTANT SCOPE

This package is for the original Bootstrap dashboard layout. It keeps
the original 800-line recovery and fallback. It does not use a
50,000-line workaround. The installer checks expected files and stops if
it cannot safely recognise the dashboard layout.

1.  WHY THE DASHBOARD CAN SHOW THE WRONG STATUS

The original dashboard searches the latest 800 lines of /var/log/svxlink
for reflector connection events. The log grows continuously. A
successful connection message can eventually move outside those 800
lines. The dashboard may then show Not Connected, Disconnected or
unknown even while the reflector remains connected.

The original status template also needed to treat the text “not
connected”, “unknown” and “none” as disconnected states, not just the
exact word “Disconnected”.

2.  WHAT THE FIX DOES

The installer: - Adds a persistent reflector-state tracker. - Uses the
latest 800 log lines to recover its state at first run and after log
rotation or truncation. - Processes only new log entries during normal
operation. - Saves the state and log position in
/var/lib/svxlink/reflector_dashboard_state.json. - Changes the dashboard
status function to read the saved state first, retaining the original
800-line fallback. - Corrects the status template so disconnected, not
connected, unknown and none are displayed in red. - Creates timestamped
backups of the individual files it changes. - Checks Python syntax and
tests the tracker and dashboard function as the svxlink user.

This is a log-event-based tracker, not an independent network test. If a
failure does not produce a recognised log message, the saved state may
temporarily remain unchanged.

The fix changes dashboard code only. It does not change radio
configuration and does not restart the SVXLink radio service.

3.  BEFORE YOU START

-   Run the commands on the Raspberry Pi.
-   Log in using an account with sudo privileges.
-   Copy only the commands in the boxes/blocks, not the Linux prompt.
-   Read the complete guide before starting.
-   If a check or installer test reports an error, stop. Do not restart
    the dashboard.
-   Keep the full backup until the fix has been tested successfully.

4.  CHECK THE EXPECTED FILES

Run:

    ls -l /opt/dashboard/services/status_service.py /opt/dashboard/services/log_service.py /opt/dashboard/templates/status.html /var/log/svxlink

All four paths must be present. If any is missing, stop and check that
this is the expected Bootstrap dashboard.

5.  BACK UP THE COMPLETE ORIGINAL DASHBOARD — DO THIS FIRST

Check that the backup name is not already in use:

    sudo test ! -e /opt/dashboard-backup-before-reflector-fix && echo "Backup name is available" || echo "STOP: backup folder already exists"

Continue only if it says:

    Backup name is available

Create the complete backup:

    sudo cp -a /opt/dashboard /opt/dashboard-backup-before-reflector-fix

Check the backup exists:

    ls -ld /opt/dashboard-backup-before-reflector-fix

Do not continue unless the backup directory is shown. Do not overwrite
or delete an earlier backup. If the name already exists, stop and choose
a different backup folder name; use that same name in the restore
command later.

6.  DOWNLOAD THE INSTALLER

After the corrected files have been uploaded and committed to the public
GitHub repository, run this command on the Pi:

    sudo wget -O /tmp/install_reflector_fix_800.py https://raw.githubusercontent.com/radiohamg6jup/svxlink-reflector-dashboard-fix/main/install_reflector_fix_800.py

This downloads the installer and saves it at
/tmp/install_reflector_fix_800.py.

Check that the file exists:

    ls -l /tmp/install_reflector_fix_800.py

If wget reports an error or the file is missing, stop. Do not run an old
installer from an earlier package.

7.  RUN THE INSTALLER

Run:

    sudo python3 /tmp/install_reflector_fix_800.py

The installer checks the expected dashboard files and code before
changing anything. It then: - Makes timestamped backups of the files it
changes. - Installs reflector_state_service.py. - Updates
get_connected_reflector() in status_service.py. - Corrects the
status.html colour condition, unless it is already corrected. - Checks
Python syntax. - Checks that the svxlink account can write to
/var/lib/svxlink. - Tests the tracker and dashboard status function as
svxlink.

The test may print connected, not connected or unknown depending on the
latest messages in the log. The important point is that both tests
finish without a Python traceback or installer error.

The installer does NOT restart either service.

IF THE INSTALLER REPORTS AN ERROR

Stop. Do not restart the dashboard. Keep the complete backup and all
timestamped backups. Copy the complete terminal output so the problem
can be checked. The installer attempts to restore the original files if
its installation checks fail.

8.  RESTART THE DASHBOARD ONLY

Do this only if the installer reports that installation and tests
completed successfully:

    sudo systemctl restart svxlink-dash.service

This reloads the web dashboard so it uses the corrected code. It does
not restart the radio service.

9.  CHECK THE DASHBOARD SERVICE

Run:

    sudo systemctl status svxlink-dash.service --no-pager

Look for:

    Active: active (running)

If the service says failed, copy the complete output and stop.

10. CHECK THE TRACKER STATE

Run:

    sudo -u svxlink python3 -c 'import sys; sys.path.insert(0,"/opt/dashboard"); from services.reflector_state_service import get_reflector_state; print(get_reflector_state())'
    

The result should be connected, not connected or unknown, without a
Python traceback. The result depends on the reflector events in the log.

11. VIEW THE SAVED STATE

Run:

    sudo cat /var/lib/svxlink/reflector_dashboard_state.json

This shows the saved state, log position and log identity. Do not edit
this file manually.

12. OPEN THE DASHBOARD

For the G4NAB setup used while preparing this fix, open:

    http://svxlink.local:5000/status

If the name svxlink.local is not configured on another Pi, use that Pi’s
IP address, port 5000 and the /status path.

13. HOW TO CHECK THE RED DISCONNECTED INDICATOR

When the tracker recognises a reflector disconnection or authentication
failure, the status function returns “not connected”. The corrected
status template treats that value as disconnected and displays it in
red.

When the tracker recognises a successful connection, it returns
“connected” and the dashboard displays green.

The tracker recognises log events such as: - authentication ok -
connection established - connected to - reflector connected -
disconnected - connection failed - connection lost - server closed
connection - authentication failed - heartbeat timeout

Do not deliberately change a working reflector password or configuration
on a live radio system just to test this unless you understand the
effect on your station.

14. IF THE DISPLAY STILL LOOKS WRONG

Show the latest 100 SVXLink log lines:

    sudo tail -n 100 /var/log/svxlink

Show the saved tracker state:

    sudo cat /var/lib/svxlink/reflector_dashboard_state.json

Copy both outputs when asking for help. Do not publish reflector
passwords, AUTH_KEY values or other credentials.

15. RESTORE THE ORIGINAL DASHBOARD

Use this only if you need to undo the complete dashboard change. These
commands restore the full backup made in Step 5.

First check that the destination for the changed dashboard is free:

    sudo test ! -e /opt/dashboard-with-reflector-fix && echo "Restore destination is available" || echo "STOP: restore destination already exists"

Continue only if it says:

    Restore destination is available

Run each command separately, in this order.

1.  Stop the dashboard:

    sudo systemctl stop svxlink-dash.service

2.  Move the changed dashboard out of the way:

    sudo mv /opt/dashboard /opt/dashboard-with-reflector-fix

3.  Restore the original dashboard backup:

    sudo cp -a /opt/dashboard-backup-before-reflector-fix /opt/dashboard

4.  Start the dashboard:

    sudo systemctl start svxlink-dash.service

5.  Check that it is running:

    sudo systemctl status svxlink-dash.service –no-pager

Keep /opt/dashboard-backup-before-reflector-fix and
/opt/dashboard-with-reflector-fix until the restored dashboard has been
checked. If /opt/dashboard-with-reflector-fix already exists, do not run
the mv command; choose another unused destination name and use it
consistently.

This restore procedure does not restart svxlink.service.

IMPORTANT REMINDERS

-   Make and verify the complete dashboard backup before installing.
-   Use the supplied installer file; do not retype its Python code.
-   If the installer cannot find the expected function or template
    layout, stop.
-   Restart svxlink-dash.service only after successful installer tests.
-   Do not restart svxlink.service for this dashboard-only fix.
-   The tracker follows recognised log events; it is not an independent
    network probe.
