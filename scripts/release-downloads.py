"""Build the layer index carried by the checksummed release manifest."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/single-lab/scripts"))
from upgrade_plan import COMPONENTS, collect, registry_layers  # noqa: E402


def check_reuse(report, images, previous, bases):
    """Catch accidental recompression even when an image was built FROM the expected digest."""
    for name, ref in bases.items():
        prior = previous["components"][name]
        identity = prior["runtime_digest" if name == "api" else "digest"]
        if ref != prior["repository"] + "@" + identity:
            raise ValueError(f"Unexpected reuse base for {name}")
        if name == "api":
            _, runtime = registry_layers({"repository": prior["repository"], "digest": identity})
        for platform, data in report["platforms"].items():
            target = data["images"][images[name]["digest"]]
            if name == "api":
                expected = runtime[platform]
                actual = target[:len(expected)]
            else:
                expected = data["images"][identity]
                actual = target
            if not expected or actual != expected:
                raise ValueError(f"Changed layers in reused {name} base on {platform}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("previous", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    previous = json.loads(args.previous.read_bytes())
    images = {
        name: {k: (args.images / f"{name.replace('_', '-')}.{k}").read_text().strip()
               for k in ("repository", "digest")}
        for name in COMPONENTS
    }
    report = collect(previous, images)
    check_reuse(report, images, previous, json.loads(os.environ.get("EXPECTED_BASES", "{}")))
    args.output.write_text(json.dumps(report) + "\n")
    print(f"### Compressed image layers from {report['previous_version']}\n")
    print("| Linux | New install | Upgrade | Missing layers |")
    print("| --- | ---: | ---: | ---: |")
    for platform, data in report["platforms"].items():
        print(f"| {platform} | {data['fresh_bytes'] / 1e6:.2f} MB | "
              f"{data['download_bytes'] / 1e6:.2f} MB | {data['missing_layers']}/{data['total_layers']} |")


if __name__ == "__main__":
    main()
