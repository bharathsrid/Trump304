"""WebSocket API handlers for real-time game communication."""

from __future__ import annotations

import json
import os
import time
import boto3

from game_logic.game import (
    start_game, handle_bid, handle_trump_selection,
    handle_card_exchange, handle_skip_exchange, handle_play_card,
    handle_ask_trump, handle_reveal_trump, get_player_view, next_game,
)
from game_logic.models import GamePhase

TIMER_LAMBDA_ARN = os.environ.get("TIMER_LAMBDA_ARN", "")
TIMER_ROLE_ARN = os.environ.get("TIMER_ROLE_ARN", "")
TURN_TIMEOUT = 30

# Global variables - will be initialized in handler
dynamodb = None
games_table = None
connections_table = None
scheduler_client = None

def _init_clients():
    """Initialize AWS clients fresh for each invocation."""
    global dynamodb, games_table, connections_table, scheduler_client
    region = os.environ.get("AWS_REGION_OVERRIDE") or os.environ.get("AWS_REGION") or "ap-south-1"
    print(f"INIT: Initializing clients for region={region}")
    print(f"INIT: GAMES_TABLE={os.environ.get('GAMES_TABLE')}, CONNECTIONS_TABLE={os.environ.get('CONNECTIONS_TABLE')}")

    # Create session and log account
    session = boto3.Session()
    creds = session.get_credentials()
    if creds:
        print(f"INIT: Credentials access_key prefix: {creds.access_key[:8]}...")

    # Use client directly instead of resource for more control
    dynamodb_client = boto3.client("dynamodb", region_name=region)

    # Log the endpoint being used
    print(f"INIT: DynamoDB endpoint: {dynamodb_client._endpoint}")

    dynamodb = boto3.resource("dynamodb", region_name=region)
    games_table = dynamodb.Table(os.environ.get("GAMES_TABLE", "Trump304Games"))
    connections_table = dynamodb.Table(os.environ.get("CONNECTIONS_TABLE", "Trump304Connections"))

    # Store the client for direct operations
    global _dynamodb_client
    _dynamodb_client = dynamodb_client

    # Log the actual table ARN
    print(f"INIT: connections_table.name={connections_table.name}, table_arn={connections_table.table_arn}")

    scheduler_client = boto3.client("scheduler", region_name=region)

_dynamodb_client = None


def _conn_table_name() -> str:
    """Return the connections table name, consistent across all operations."""
    return os.environ.get("CONNECTIONS_TABLE", "Trump304Connections")


def handler(event, context):
    """Main WebSocket handler — routes by route key."""
    # Initialize clients fresh for each invocation to avoid container reuse issues
    _init_clients()

    # Log the full event for debugging
    print(f"HANDLER: Full event keys: {list(event.keys())}")
    print(f"HANDLER: requestContext keys: {list(event.get('requestContext', {}).keys())}")

    route_key = event.get("requestContext", {}).get("routeKey", "")
    connection_id = event["requestContext"]["connectionId"]
    domain = event["requestContext"]["domainName"]
    stage = event["requestContext"]["stage"]

    endpoint_url = f"https://{domain}/{stage}"
    apigw = boto3.client(
        "apigatewaymanagementapi",
        endpoint_url=endpoint_url,
    )

    try:
        if route_key == "$connect":
            return _on_connect(event, connection_id)
        elif route_key == "$disconnect":
            return _on_disconnect(event, connection_id)
        elif route_key == "$default" or route_key == "message":
            body = json.loads(event.get("body", "{}"))
            return _on_message(connection_id, body, apigw)
        else:
            return {"statusCode": 400}
    except Exception as e:
        print(f"Error: {e}")
        return {"statusCode": 500}


def _on_connect(event, connection_id: str) -> dict:
    """Handle new WebSocket connection."""
    params = event.get("queryStringParameters") or {}
    game_code = params.get("game_code", "").upper()
    player_id = params.get("player_id", "")

    print(f"CONNECT: game_code={game_code}, player_id={player_id}, connection_id={connection_id}")

    if not game_code or not player_id:
        return {"statusCode": 400}

    # Load game and find player
    state = _load_game_state(game_code)
    if state is None:
        print(f"CONNECT: Game not found: {game_code}")
        return {"statusCode": 404}

    player = state.get_player_by_id(player_id)
    if player is None:
        print(f"CONNECT: Player not found: {player_id}")
        return {"statusCode": 403}

    # Store connection mapping - use TransactWriteItems for guaranteed write
    try:
        table_name = _conn_table_name()
        print(f"CONNECT: Attempting to write to table {table_name}")

        # Use TransactWriteItems for guaranteed atomic write
        result = _dynamodb_client.transact_write_items(
            TransactItems=[
                {
                    "Put": {
                        "TableName": table_name,
                        "Item": {
                            "connection_id": {"S": connection_id},
                            "game_code": {"S": game_code},
                            "player_id": {"S": player_id},
                            "seat": {"N": str(player.seat)},
                            "connected_at": {"N": str(int(time.time()))},
                        },
                    }
                }
            ],
            ReturnConsumedCapacity="TOTAL"
        )
        print(f"CONNECT: transact_write_items result: {result}")

        # Verify the write using client
        verify = _dynamodb_client.get_item(
            TableName=table_name,
            Key={"connection_id": {"S": connection_id}},
            ConsistentRead=True
        )
        print(f"CONNECT: Verification read (consistent): {verify.get('Item')}")
        print(f"CONNECT: Stored connection for seat {player.seat}")
    except Exception as e:
        print(f"CONNECT ERROR: Failed to store connection: {e}")
        import traceback
        traceback.print_exc()
        raise

    # Update player's connection_id in game state
    player.connection_id = connection_id
    _save_game_state(state)

    # Build WebSocket client for broadcasting to other players
    endpoint_url = f"https://{event['requestContext']['domainName']}/{event['requestContext']['stage']}"
    apigw = boto3.client(
        "apigatewaymanagementapi",
        endpoint_url=endpoint_url,
    )

    # Broadcast updated game state to OTHER connected players.
    for p in state.players:
        if p.connection_id and p.connection_id != connection_id:
            view = get_player_view(state, p.seat)
            _send(apigw, p.connection_id, {"event": "game_state", **view})

    # NOTE: We cannot send to this new connection yet — API Gateway
    # does not deliver messages during $connect.  The client must send
    # a "sync" action after onopen to receive the current game state.

    return {"statusCode": 200}


def _on_disconnect(event, connection_id: str) -> dict:
    """Handle WebSocket disconnection."""
    table_name = _conn_table_name()

    rc = event.get("requestContext", {})
    print(f"DISCONNECT: connection_id={connection_id} reason={rc.get('disconnectReason', '?')} statusCode={rc.get('disconnectStatusCode', '?')}")

    # Look up connection using low level client (same as $connect uses)
    resp = _dynamodb_client.get_item(
        TableName=table_name,
        Key={"connection_id": {"S": connection_id}},
    )
    conn = resp.get("Item")

    if conn:
        game_code = conn["game_code"]["S"]
        player_id = conn["player_id"]["S"]

        # Clear connection_id from game state — but ONLY if it still
        # matches this connection_id.  If the player already reconnected
        # with a new connection_id, we must NOT clobber it (race fix).
        state = _load_game_state(game_code)
        if state:
            player = state.get_player_by_id(player_id)
            if player:
                if player.connection_id == connection_id:
                    player.connection_id = None
                    _save_game_state(state)
                    print(f"DISCONNECT: Cleared connection for player {player_id}")
                else:
                    print(f"DISCONNECT: Skipping — player already has newer connection {player.connection_id}")
            else:
                print(f"DISCONNECT: Player {player_id} not found in game {game_code}")
        else:
            print(f"DISCONNECT: Game {game_code} not found")

        _dynamodb_client.delete_item(
            TableName=table_name,
            Key={"connection_id": {"S": connection_id}},
        )
    else:
        print(f"DISCONNECT: connection {connection_id} not in table (already cleaned up?)")

    return {"statusCode": 200}


def _on_message(connection_id: str, body: dict, apigw) -> dict:
    """Route incoming WebSocket messages to appropriate handler."""
    action = body.get("action", "")

    if action != "ping":
        print(f"Action: {action} | connection: {connection_id}")

    # Look up which game this connection belongs to (use low-level client)
    # Use ConsistentRead to ensure connection written by $connect transact_write_items is visible
    table_name = _conn_table_name()
    resp = _dynamodb_client.get_item(
        TableName=table_name,
        Key={"connection_id": {"S": connection_id}},
        ConsistentRead=True,
    )
    conn = resp.get("Item")
    if not conn:
        print(f"403: connection not found: {connection_id}")
        # Tell the client its connection is stale so it can reconnect
        try:
            apigw.post_to_connection(
                ConnectionId=connection_id,
                Data=json.dumps({"error": "reconnect"}).encode("utf-8"),
            )
        except Exception:
            pass
        return {"statusCode": 403}

    game_code = conn["game_code"]["S"]
    seat = int(conn["seat"]["N"])

    state = _load_game_state(game_code)
    if state is None:
        _send(apigw, connection_id, {"error": "Game not found"})
        return {"statusCode": 404}

    result = None

    if action == "start_game":
        success, msg = start_game(state)
        if success:
            _save_game_state(state)
            _broadcast_game_state(state, apigw)
            return {"statusCode": 200}
        else:
            _send(apigw, connection_id, {"error": msg})
            return {"statusCode": 200}

    elif action == "bid":
        amount = body.get("amount")
        success, result = handle_bid(state, seat, amount)

    elif action == "pass":
        success, result = handle_bid(state, seat, None)

    elif action == "select_trump":
        suit = body.get("suit", "")
        card = body.get("card", "")
        success, result = handle_trump_selection(state, seat, suit, card)

    elif action == "exchange_cards":
        cards = body.get("cards", [])
        success, result = handle_card_exchange(state, seat, cards)

    elif action == "skip_exchange":
        success, result = handle_skip_exchange(state, seat)

    elif action == "play_card":
        card = body.get("card", "")
        success, result = handle_play_card(state, seat, card)

    elif action == "ask_trump":
        success, result = handle_ask_trump(state, seat)
        if success:
            _save_game_state(state)
            _broadcast_event(state, result, apigw)
            _broadcast_game_state(state, apigw)
            return {"statusCode": 200}

    elif action == "reveal_trump":
        success, result = handle_reveal_trump(state, seat)
        if success:
            _save_game_state(state)
            _broadcast_event(state, result, apigw)
            _broadcast_game_state(state, apigw)
            return {"statusCode": 200}

    elif action == "next_game":
        success, msg = next_game(state)
        if success:
            _save_game_state(state)
            _broadcast_game_state(state, apigw)
            return {"statusCode": 200}
        else:
            _send(apigw, connection_id, {"error": msg})
            return {"statusCode": 200}

    elif action == "ping":
        return {"statusCode": 200}

    elif action == "sync":
        view = get_player_view(state, seat)
        _send(apigw, connection_id, {"event": "game_state", **view})
        return {"statusCode": 200}

    else:
        _send(apigw, connection_id, {"error": f"Unknown action: {action}"})
        return {"statusCode": 200}

    if result is None:
        return {"statusCode": 200}

    if not success:
        _send(apigw, connection_id, result)
        return {"statusCode": 200}

    _save_game_state(state)

    # Broadcast result to all players
    _broadcast_event(state, result, apigw)

    # Broadcast updated game state to each player (personalized view)
    _broadcast_game_state(state, apigw)

    # Schedule turn timer if it's someone's turn
    if state.phase == GamePhase.PLAYING and state.turn_seat is not None:
        _schedule_turn_timer(state)

    return {"statusCode": 200}


def _broadcast_game_state(state, apigw) -> None:
    """Send personalized game state to each connected player."""
    for player in state.players:
        if player.connection_id:
            view = get_player_view(state, player.seat)
            _send(apigw, player.connection_id, {"event": "game_state", **view})


def _broadcast_event(state, event_data: dict, apigw) -> None:
    """Send an event to all connected players."""
    for player in state.players:
        if player.connection_id:
            _send(apigw, player.connection_id, event_data)


def _json_default(obj):
    """Handle Decimal and other types that json.dumps can't serialize."""
    from decimal import Decimal
    if isinstance(obj, Decimal):
        return int(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def _send(apigw, connection_id: str, data: dict, skip_delete: bool = False) -> None:
    """Send a message to a WebSocket connection."""
    try:
        apigw.post_to_connection(
            ConnectionId=connection_id,
            Data=json.dumps(data, default=_json_default).encode("utf-8"),
        )
    except apigw.exceptions.GoneException:
        if skip_delete:
            return
        # Connection truly gone — clean up (use low-level client)
        try:
            _dynamodb_client.delete_item(
                TableName=_conn_table_name(),
                Key={"connection_id": {"S": connection_id}},
            )
        except Exception:
            pass
    except Exception as e:
        # Transient error — log but don't delete the connection
        print(f"_send error to {connection_id}: {e}")


def _schedule_turn_timer(state) -> None:
    """Schedule a turn timeout using EventBridge Scheduler."""
    from datetime import datetime, timezone, timedelta
    deadline = datetime.now(timezone.utc) + timedelta(seconds=TURN_TIMEOUT)
    state.turn_deadline = deadline.isoformat()

    schedule_name = f"turn-{state.game_code}-{state.trick_number}-{state.turn_seat}"

    try:
        scheduler_client.create_schedule(
            Name=schedule_name,
            GroupName="trump304-timers",
            ScheduleExpression=f"at({deadline.strftime('%Y-%m-%dT%H:%M:%S')})",
            FlexibleTimeWindow={"Mode": "OFF"},
            Target={
                "Arn": TIMER_LAMBDA_ARN,
                "RoleArn": TIMER_ROLE_ARN,
                "Input": json.dumps({
                    "game_code": state.game_code,
                    "seat": state.turn_seat,
                    "trick_number": state.trick_number,
                }),
            },
            ActionAfterCompletion="DELETE",
        )
    except Exception as e:
        print(f"Failed to schedule timer: {e}")


def _save_game_state(state) -> None:
    from _serialization import serialize_game_state
    item = serialize_game_state(state)
    item["ttl"] = int(time.time()) + 24 * 60 * 60
    games_table.put_item(Item=item)


def _load_game_state(code: str):
    response = games_table.get_item(Key={"game_code": code})
    item = response.get("Item")
    if not item:
        return None
    from _serialization import deserialize_game_state
    return deserialize_game_state(item)
