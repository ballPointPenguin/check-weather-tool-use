"""
Ring 1: Single Tool, Single Turn
- One tool: get_weather (calls Open-Meteo, no API key needed)
- Claude fetches current conditions for Minneapolis and writes a report to weather_report.txt
"""

import json
import urllib.request
from datetime import datetime

import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic()

TOOLS = [
    {
        "name": "get_weather",
        "description": (
            "Fetch current weather conditions for a location using the Open-Meteo API. "
            "Returns temperature, feels-like, humidity, wind, and precipitation."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "latitude": {"type": "number", "description": "Latitude of the location"},
                "longitude": {"type": "number", "description": "Longitude of the location"},
                "location_name": {
                    "type": "string",
                    "description": "Human-readable name for display in the report",
                },
            },
            "required": ["latitude", "longitude", "location_name"],
        },
    }
]


def get_weather(latitude: float, longitude: float, location_name: str) -> dict:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={latitude}&longitude={longitude}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m"
        ",wind_speed_10m,wind_direction_10m,weather_code,precipitation"
        "&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"
    )
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read())
    return {
        "location": location_name,
        "current": data["current"],
        "units": data["current_units"],
    }


def run_tool(name: str, inputs: dict) -> dict:
    if name == "get_weather":
        return get_weather(**inputs)
    raise ValueError(f"Unknown tool: {name}")


def main():
    messages = [
        {
            "role": "user",
            "content": (
                "What's the current weather in Minneapolis, MN? "
                "Fetch the data and write a concise, readable summary with all the key conditions."
            ),
        }
    ]

    # Turn 1: Claude decides to call get_weather
    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        tools=TOOLS,
        messages=messages,
    )

    print(f"stop_reason: {response.stop_reason}")

    tool_use = next(b for b in response.content if b.type == "tool_use")
    print(f"tool call: {tool_use.name}({json.dumps(tool_use.input)})")

    tool_result = run_tool(tool_use.name, tool_use.input)
    print(f"tool result: {json.dumps(tool_result, indent=2)}\n")

    # Turn 2: send result back, Claude writes the report
    messages.append({"role": "assistant", "content": response.content})
    messages.append({
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": tool_use.id,
                "content": json.dumps(tool_result),
            }
        ],
    })

    final = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        tools=TOOLS,
        messages=messages,
    )

    report = next(b.text for b in final.content if b.type == "text")
    print("--- Weather Report ---")
    print(report)

    # Side effect: persist the report
    output_path = "weather_report.txt"
    with open(output_path, "w") as f:
        f.write(f"Generated: {datetime.now().isoformat()}\n\n")
        f.write(report)
    print(f"\nSaved to {output_path}")


if __name__ == "__main__":
    main()
