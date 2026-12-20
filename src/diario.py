from src import ingesta, sisap


def main() -> None:
    print("=== corrida diaria: minorista ===")
    ingesta.main()
    print("=== corrida diaria: mayorista ===")
    sisap.main()


if __name__ == "__main__":
    main()
