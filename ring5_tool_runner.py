"""
Ring 5: Tool Runner
New vs Ring 4:
- @beta_tool replaces hand-written TOOLS schema dicts; inferred from type hints + docstring
- tool_runner replaces the while loop, message history management, and error wrapping
- get_weather is built inside main() as a closure to capture use_metric without it
  becoming a tool parameter that Claude has to fill in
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


@anthropic.beta_tool
def geocode_location(query: str) -> str:
    """Convert a location name to coordinates. Returns up to 3 matches with
    country, region, and population so you can select the best one.
    Pass only the city name — omit state/country suffixes (e.g. 'Minneapolis' not 'Minneapolis, MN')."""
    url = (
        "https://geocoding-api.open-meteo.com/v1/search"
        f"?name={urllib.parse.quote(query)}&count=3&language=en"
    )
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read())
    results = data.get("results", [])
    if not results:
        raise ValueError(
            f"No locations found for {query!r}. Try a different spelling or add a country name."
        )
    return json.dumps({
        "matches": [
            {
                "name": r["name"],
                "country": r.get("country", ""),
                "admin1": r.get("admin1", ""),
                "latitude": r["latitude"],
                "longitude": r["longitude"],
                "population": r.get("population", 0),
            }
            for r in results
        ]
    })


def make_weather_tool(use_metric: bool):
    """Returns a get_weather tool closed over use_metric."""

    @anthropic.beta_tool
    def get_weather(latitude: float, longitude: float, location_name: str) -> str:
        """Fetch current weather for a location via Open-Meteo. Returns temperature,
        feels-like, humidity, wind speed/direction, and precipitation."""
        if not (-90 <= latitude <= 90):
            raise ValueError(f"Invalid latitude {latitude}: must be between -90 and 90.")
        if not (-180 <= longitude <= 180):
            raise ValueError(f"Invalid longitude {longitude}: must be between -180 and 180.")

        units = (
            "temperature_unit=celsius&wind_speed_unit=kmh&precipitation_unit=mm"
            if use_metric
            else "temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"
        )
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={latitude}&longitude={longitude}"
            "&current=temperature_2m,apparent_temperature,relative_humidity_2m"
            f",wind_speed_10m,wind_direction_10m,weather_code,precipitation&{units}"
        )
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read())
        return json.dumps({
            "location": location_name,
            "current": data["current"],
            "units": data["current_units"],
        })

    return get_weather


def main():
    parser = argparse.ArgumentParser(description="Fetch a weather report via Claude + Open-Meteo")
    parser.add_argument("location", nargs="?", default="Minneapolis")
    parser.add_argument("--use-metric", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()

    unit_label = "metric" if args.use_metric else "imperial"
    print(f"Location: {args.location} | Units: {unit_label}\n")

    final = client.beta.messages.tool_runner(
        model="claude-haiku-4-5",
        max_tokens=1024,
        tools=[geocode_location, make_weather_tool(args.use_metric)],
        messages=[{
            "role": "user",
            "content": (
                f"What's the current weather in {args.location}? "
                f"First look up the coordinates, then fetch the weather. "
                f"Write a concise, readable summary using {unit_label} units."
            ),
        }],
    ).until_done()

    report = next(b.text for b in final.content if b.type == "text")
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
