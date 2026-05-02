"""
Ring 2: Agentic Loop + CLI Args
New vs Ring 1:
- argparse: location (positional, default Minneapolis) and --use-metric/--no-use-metric
- while loop: keeps sending tool results back until stop_reason != "tool_use"
- processes ALL tool_use blocks per response, not just the first
- use_metric toggles API unit system; units label included in report prompt
"""

import argparse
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
    if name == "get_weather":
        return get_weather(**inputs, use_metric=use_metric)
    raise ValueError(f"Unknown tool: {name}")


def main():
    parser = argparse.ArgumentParser(description="Fetch a weather report via Claude + Open-Meteo")
    parser.add_argument("location", nargs="?", default="Minneapolis",
                        help="City or location to fetch weather for (default: Minneapolis)")
    parser.add_argument("--use-metric", action=argparse.BooleanOptionalAction, default=True,
                        help="Use metric units (default: true; --no-use-metric for imperial)")
    args = parser.parse_args()

    unit_label = "metric" if args.use_metric else "imperial"
    print(f"Location: {args.location} | Units: {unit_label}\n")

    messages = [
        {
            "role": "user",
            "content": (
                f"What's the current weather in {args.location}? "
                f"Fetch the data and write a concise, readable summary with all key conditions. "
                f"Use {unit_label} units in your report."
            ),
        }
    ]

    # Agentic loop: keep going until Claude stops calling tools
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

        # Collect results for ALL tool_use blocks in this response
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
