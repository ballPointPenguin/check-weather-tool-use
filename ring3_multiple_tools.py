"""
Ring 3: Multiple Tools
New vs Ring 2:
- second tool: geocode_location resolves a name to coordinates
- Claude chains the two tools: geocode_location first, then get_weather
- the loop already handled multiple tool_use blocks per response (Ring 2);
  here that actually gets exercised as Claude works through the chain
"""

import argparse
import json
import urllib.parse
import urllib.request
from datetime import datetime

import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic()

TOOLS = [
    {
        "name": "geocode_location",
        "description": (
            "Convert a location name to coordinates. Returns up to 3 matches with "
            "country, region, and population so you can select the best one."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Location name to search (e.g. 'Paris, France' or 'Springfield')",
                }
            },
            "required": ["query"],
        },
    },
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
    },
]


def geocode_location(query: str) -> dict:
    url = (
        "https://geocoding-api.open-meteo.com/v1/search"
        f"?name={urllib.parse.quote(query)}&count=3&language=en"
    )
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read())
    return {
        "matches": [
            {
                "name": r["name"],
                "country": r.get("country", ""),
                "admin1": r.get("admin1", ""),
                "latitude": r["latitude"],
                "longitude": r["longitude"],
                "population": r.get("population", 0),
            }
            for r in data.get("results", [])
        ]
    }


def get_weather(latitude: float, longitude: float, location_name: str, use_metric: bool) -> dict:
    if use_metric:
        units = "temperature_unit=celsius&wind_speed_unit=kmh&precipitation_unit=mm"
    else:
        units = "temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"

    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={latitude}&longitude={longitude}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m"
        ",wind_speed_10m,wind_direction_10m,weather_code,precipitation"
        f"&{units}"
    )
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read())
    return {
        "location": location_name,
        "current": data["current"],
        "units": data["current_units"],
    }


def run_tool(name: str, inputs: dict, use_metric: bool) -> dict:
    if name == "geocode_location":
        return geocode_location(**inputs)
    if name == "get_weather":
        return get_weather(**inputs, use_metric=use_metric)
    raise ValueError(f"Unknown tool: {name}")


def main():
    parser = argparse.ArgumentParser(description="Fetch a weather report via Claude + Open-Meteo")
    parser.add_argument("location", nargs="?", default="Minneapolis")
    parser.add_argument("--use-metric", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()

    unit_label = "metric" if args.use_metric else "imperial"
    print(f"Location: {args.location} | Units: {unit_label}\n")

    messages = [
        {
            "role": "user",
            "content": (
                f"What's the current weather in {args.location}? "
                f"First look up the coordinates, then fetch the weather. "
                f"Write a concise, readable summary using {unit_label} units."
            ),
        }
    ]

    while True:
        response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=1024,
            tools=TOOLS,
            messages=messages,
        )

        print(f"stop_reason: {response.stop_reason}")

        if response.stop_reason != "tool_use":
            break

        messages.append({"role": "assistant", "content": response.content})
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            print(f"tool call: {block.name}({json.dumps(block.input)})")
            result = run_tool(block.name, block.input, args.use_metric)
            print(f"tool result: {json.dumps(result, indent=2)}\n")
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(result),
            })

        messages.append({"role": "user", "content": tool_results})

    report = next(b.text for b in response.content if b.type == "text")
    print("--- Weather Report ---")
    print(report)

    output_path = "weather_report.txt"
    with open(output_path, "w") as f:
        f.write(f"Generated: {datetime.now().isoformat()}\n")
        f.write(f"Location: {args.location} | Units: {unit_label}\n\n")
        f.write(report)
    print(f"\nSaved to {output_path}")


if __name__ == "__main__":
    main()
