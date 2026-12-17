# Mo-SEN Studio by Myra’s Global Tech

This project combines the team's existing game library with the LiDAR calibration and floor-touch setup in a two-tab dashboard.

## Dashboard

- **Game Library** opens the original game launcher. Its game cards, thumbnails, player-name prompt, solo and multiplayer options, game-duration selector, sound, leaderboard, and fullscreen controls are retained.
- **Admin** asks for the fixed administrator code, then opens the LiDAR setup and fullscreen touch preview.
- The game modules remain in `Frontend/games/`. The dashboard discovers JavaScript modules from that folder through the backend endpoint, a manifest, or a static directory listing. Add a `.js` game module there to have it appear in the library. Keep the module's existing registration format.
- Calibrated LiDAR contacts are forwarded to the game library as floor inputs. Existing game artwork, thumbnails, player setup, and menus are preserved; their hit checks use the global Admin hit-area setting where the game has target collisions. Position-steering games such as Road Racing use a continuous lane position, so the target hit-area setting does not change their steering. New game modules can opt in with the shared `window.FLOOR_TOUCH.radiusPx(point, width, height)` helper.

The administrator code is a client-side access gate for the setup UI. It is not secure authentication against someone who can inspect or change the downloaded frontend source.

## Run locally

Use a desktop version of Chrome or Edge. The browser app needs a secure context for Web Serial; `http://localhost` is supported. Opening the HTML files directly may not support serial access or the dashboard's same-origin communication.

From the project root, install the backend dependencies and start the app:

```sh
cd Backend
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open `http://localhost:8000`. Connect the LiDAR from **Admin**, select its serial port and baud rate, then follow the scan-zone and calibration steps. Drag the four corner handles onto the four block returns visible in the live scan. The mapped fullscreen preview shows the current touch positions. Adjust Foot touch offset X/Y for consistent leg-to-foot alignment, and use Global hit area to enlarge target contact zones across games. Point radius merges nearby scan returns; it is not a game hit-area control. Export or import a calibration JSON from the calibration screen.

The app does not generate simulated player input unless simulation is explicitly enabled for development. For real LiDAR operation, connect the sensor to the machine running the backend and configure `LIDAR_PORT` and, if needed, `LIDAR_BAUDRATE` in the backend environment.

## Deploy

Run the FastAPI service on the same machine as the LiDAR. From `Backend`, install `requirements.txt` and run:

```sh
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

Set `LIDAR_PORT` and, if needed, `LIDAR_BAUDRATE` for the attached sensor. A remote website cannot access a serial device attached to another computer; for projector installations, serve the dashboard locally from the LiDAR host. The frontend can be configured with `window.FLOOR_BACKEND_URL` when the API is on a different host.

Leaderboard scores are stored in `Backend/leaderboard.sqlite3` by default. Set `LEADERBOARD_DB_PATH` to a persistent path if scores should survive redeployments.

## Calibration file

Use the Admin calibration screen's export and import controls to save and restore the calibration JSON, including the mapping and relevant scan settings. Point-radius adjustments do not invalidate the perspective mapping.
