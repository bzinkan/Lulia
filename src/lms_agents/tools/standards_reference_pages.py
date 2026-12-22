"""PDF pages in the adopted C3, NGSS and Oregon tables, keyed by exact document digest.

Recheck against the public files with python -m scripts.check_reference_pages DIRECTORY.
These links offer no evidence of local adoption, course fit or approval on their own.
"""

_TABLES = {
    "c0184384dc84a701c278aae8397b28a3ea02c1f920b5a542fc49c247fb0fa06f": {
        10: ("K.C.PI.1", "K.C.IR.2", "K.C.IR.3", "K.C.DP.4"),
        11: ("K.C.DP.5", "K.C.CE.6"),
        12: ("K.G.GR.1", "K.G.GR.2", "K.G.MM.4", "K.G.MM.5", "K.G.HI.6"),
        13: ("K.G.HI.7", "K.G.HI.8", "K.E.ES.1", "K.E.ES.2", "K.E.IC.3"),
        14: ("K.H.CH.1", "K.H.CC.2", "K.H.CE.3", "K.H.CP.4"),
    },
    "8239d89be5326998f3ad2a8592a76ce9fc3ee6a37654c7fa09a4da341c712c38": {
        24: (
            "D1.1.K-2", "D1.1.3-5", "D1.1.6-8", "D1.1.9-12", "D1.2.K-2", "D1.2.3-5",
            "D1.2.6-8", "D1.2.9-12",
        ),
        25: (
            "D1.3.K-2", "D1.3.3-5", "D1.3.6-8", "D1.3.9-12", "D1.4.K-2", "D1.4.3-5",
            "D1.4.6-8", "D1.4.9-12", "D1.5.K-2", "D1.5.3-5", "D1.5.6-8", "D1.5.9-12",
        ),
        32: (
            "D2.CIV.1.K-2", "D2.CIV.1.3-5", "D2.CIV.1.6-8", "D2.CIV.1.9-12", "D2.CIV.2.K-2", "D2.CIV.2.3-5",
            "D2.CIV.2.6-8", "D2.CIV.2.9-12", "D2.CIV.3.K-2", "D2.CIV.3.3-5", "D2.CIV.3.6-8", "D2.CIV.3.9-12",
            "D2.CIV.4.3-5", "D2.CIV.4.6-8", "D2.CIV.4.9-12", "D2.CIV.5.K-2", "D2.CIV.5.3-5", "D2.CIV.5.6-8",
            "D2.CIV.5.9-12", "D2.CIV.6.K-2", "D2.CIV.6.3-5", "D2.CIV.6.6-8", "D2.CIV.6.9-12",
        ),
        33: (
            "D2.CIV.7.K-2", "D2.CIV.7.3-5", "D2.CIV.7.6-8", "D2.CIV.7.9-12", "D2.CIV.8.K-2", "D2.CIV.8.3-5",
            "D2.CIV.8.6-8", "D2.CIV.8.9-12", "D2.CIV.9.K-2", "D2.CIV.9.3-5", "D2.CIV.9.6-8", "D2.CIV.9.9-12",
            "D2.CIV.10.K-2", "D2.CIV.10.3-5", "D2.CIV.10.6-8", "D2.CIV.10.9-12",
        ),
        34: (
            "D2.CIV.11.K-2", "D2.CIV.11.3-5", "D2.CIV.11.6-8", "D2.CIV.11.9-12", "D2.CIV.12.K-2", "D2.CIV.12.3-5",
            "D2.CIV.12.6-8", "D2.CIV.12.9-12", "D2.CIV.13.3-5", "D2.CIV.13.6-8", "D2.CIV.13.9-12", "D2.CIV.14.K-2",
            "D2.CIV.14.3-5", "D2.CIV.14.6-8", "D2.CIV.14.9-12",
        ),
        36: (
            "D2.ECO.1.K-2", "D2.ECO.1.3-5", "D2.ECO.1.6-8", "D2.ECO.1.9-12", "D2.ECO.2.K-2", "D2.ECO.2.3-5",
            "D2.ECO.2.6-8", "D2.ECO.2.9-12",
        ),
        37: (
            "D2.ECO.3.K-2", "D2.ECO.3.3-5", "D2.ECO.3.6-8", "D2.ECO.3.9-12", "D2.ECO.4.K-2", "D2.ECO.4.3-5",
            "D2.ECO.4.6-8", "D2.ECO.4.9-12", "D2.ECO.5.K-2", "D2.ECO.5.3-5", "D2.ECO.5.6-8", "D2.ECO.5.9-12",
            "D2.ECO.6.K-2", "D2.ECO.6.3-5", "D2.ECO.6.6-8", "D2.ECO.6.9-12", "D2.ECO.7.K-2", "D2.ECO.7.3-5",
            "D2.ECO.7.6-8", "D2.ECO.7.9-12", "D2.ECO.8.3-5", "D2.ECO.8.6-8", "D2.ECO.8.9-12", "D2.ECO.9.K-2",
            "D2.ECO.9.3-5", "D2.ECO.9.6-8", "D2.ECO.9.9-12",
        ),
        38: (
            "D2.ECO.10.K-2", "D2.ECO.10.3-5", "D2.ECO.10.6-8", "D2.ECO.10.9-12", "D2.ECO.11.3-5", "D2.ECO.11.6-8",
            "D2.ECO.11.9-12", "D2.ECO.12.K-2", "D2.ECO.12.3-5", "D2.ECO.12.6-8", "D2.ECO.12.9-12", "D2.ECO.13.K-2",
            "D2.ECO.13.3-5", "D2.ECO.13.6-8", "D2.ECO.13.9-12",
        ),
        39: (
            "D2.ECO.14.K-2", "D2.ECO.14.3-5", "D2.ECO.14.6-8", "D2.ECO.14.9-12", "D2.ECO.15.K-2", "D2.ECO.15.3-5",
            "D2.ECO.15.6-8", "D2.ECO.15.9-12",
        ),
        41: (
            "D2.GEO.1.K-2", "D2.GEO.1.3-5", "D2.GEO.1.6-8", "D2.GEO.1.9-12", "D2.GEO.2.K-2", "D2.GEO.2.3-5",
            "D2.GEO.2.6-8", "D2.GEO.2.9-12", "D2.GEO.3.K-2", "D2.GEO.3.3-5", "D2.GEO.3.6-8", "D2.GEO.3.9-12",
        ),
        42: (
            "D2.GEO.4.K-2", "D2.GEO.4.3-5", "D2.GEO.4.6-8", "D2.GEO.4.9-12", "D2.GEO.5.K-2", "D2.GEO.5.3-5",
            "D2.GEO.5.6-8", "D2.GEO.5.9-12", "D2.GEO.6.K-2", "D2.GEO.6.3-5", "D2.GEO.6.6-8", "D2.GEO.6.9-12",
        ),
        43: (
            "D2.GEO.7.K-2", "D2.GEO.7.3-5", "D2.GEO.7.6-8", "D2.GEO.7.9-12", "D2.GEO.8.K-2", "D2.GEO.8.3-5",
            "D2.GEO.8.6-8", "D2.GEO.8.9-12", "D2.GEO.9.K-2", "D2.GEO.9.3-5", "D2.GEO.9.6-8", "D2.GEO.9.9-12",
        ),
        44: (
            "D2.GEO.10.K-2", "D2.GEO.10.3-5", "D2.GEO.10.6-8", "D2.GEO.10.9-12", "D2.GEO.11.K-2", "D2.GEO.11.3-5",
            "D2.GEO.11.6-8", "D2.GEO.11.9-12", "D2.GEO.12.K-2", "D2.GEO.12.3-5", "D2.GEO.12.6-8", "D2.GEO.12.9-12",
        ),
        46: (
            "D2.HIS.1.K-2", "D2.HIS.1.3-5", "D2.HIS.1.6-8", "D2.HIS.1.9-12", "D2.HIS.2.K-2", "D2.HIS.2.3-5",
            "D2.HIS.2.6-8", "D2.HIS.2.9-12", "D2.HIS.3.K-2", "D2.HIS.3.3-5", "D2.HIS.3.6-8", "D2.HIS.3.9-12",
        ),
        47: (
            "D2.HIS.4.K-2", "D2.HIS.4.3-5", "D2.HIS.4.6-8", "D2.HIS.4.9-12", "D2.HIS.5.3-5", "D2.HIS.5.6-8",
            "D2.HIS.5.9-12", "D2.HIS.6.K-2", "D2.HIS.6.3-5", "D2.HIS.6.6-8", "D2.HIS.6.9-12", "D2.HIS.7.9-12",
            "D2.HIS.8.9-12",
        ),
        48: (
            "D2.HIS.9.K-2", "D2.HIS.9.3-5", "D2.HIS.9.6-8", "D2.HIS.9.9-12", "D2.HIS.10.K-2", "D2.HIS.10.3-5",
            "D2.HIS.10.6-8", "D2.HIS.10.9-12", "D2.HIS.11.K-2", "D2.HIS.11.3-5", "D2.HIS.11.6-8", "D2.HIS.11.9-12",
            "D2.HIS.12.K-2", "D2.HIS.12.3-5", "D2.HIS.12.6-8", "D2.HIS.12.9-12", "D2.HIS.13.3-5", "D2.HIS.13.6-8",
            "D2.HIS.13.9-12",
        ),
        49: (
            "D2.HIS.14.K-2", "D2.HIS.14.3-5", "D2.HIS.14.6-8", "D2.HIS.14.9-12", "D2.HIS.15.6-8", "D2.HIS.15.9-12",
            "D2.HIS.16.K-2", "D2.HIS.16.3-5", "D2.HIS.16.6-8", "D2.HIS.16.9-12", "D2.HIS.17.3-5", "D2.HIS.17.6-8",
            "D2.HIS.17.9-12",
        ),
        54: (
            "D3.1.K-2", "D3.1.3-5", "D3.1.6-8", "D3.1.9-12", "D3.2.K-2", "D3.2.3-5",
            "D3.2.6-8", "D3.2.9-12",
        ),
        55: (
            "D3.3.3-5", "D3.3.6-8", "D3.3.9-12", "D3.4.3-5", "D3.4.6-8", "D3.4.9-12",
        ),
        60: (
            "D4.1.K-2", "D4.1.3-5", "D4.1.6-8", "D4.1.9-12", "D4.2.K-2", "D4.2.3-5",
            "D4.2.6-8", "D4.2.9-12", "D4.3.K-2", "D4.3.3-5", "D4.3.6-8", "D4.3.9-12",
        ),
        61: (
            "D4.4.K-2", "D4.4.3-5", "D4.4.6-8", "D4.4.9-12", "D4.5.K-2", "D4.5.3-5",
            "D4.5.6-8", "D4.5.9-12",
        ),
        62: (
            "D4.6.K-2", "D4.6.3-5", "D4.6.6-8", "D4.6.9-12", "D4.7.K-2", "D4.7.3-5",
            "D4.7.6-8", "D4.7.9-12", "D4.8.K-2", "D4.8.3-5", "D4.8.6-8", "D4.8.9-12",
        ),
    },
    "2b1ed9d03fbb1064a144cda38b29533bf9103ea15bb82cd246502a7f944b7916": {
        5: (
            "K-PS2-1", "K-PS2-2",
        ),
        6: (
            "K-LS1-1", "K-ESS2-2", "K-ESS3-1", "K-ESS3-3",
        ),
        7: (
            "K-PS3-1", "K-PS3-2", "K-ESS2-1", "K-ESS3-2",
        ),
        9: (
            "1-PS4-1", "1-PS4-2", "1-PS4-3", "1-PS4-4",
        ),
        10: (
            "1-LS1-1", "1-LS1-2", "1-LS3-1",
        ),
        11: (
            "1-ESS1-1", "1-ESS1-2",
        ),
        13: (
            "2-PS1-1", "2-PS1-2", "2-PS1-3", "2-PS1-4",
        ),
        14: (
            "2-LS2-1", "2-LS2-2", "2-LS4-1",
        ),
        15: (
            "2-ESS1-1", "2-ESS2-1", "2-ESS2-2", "2-ESS2-3",
        ),
        16: (
            "K-2-ETS1-1", "K-2-ETS1-2", "K-2-ETS1-3",
        ),
        18: (
            "3-PS2-1", "3-PS2-2", "3-PS2-3", "3-PS2-4",
        ),
        19: (
            "3-LS2-1", "3-LS4-1", "3-LS4-3", "3-LS4-4",
        ),
        20: (
            "3-LS1-1", "3-LS3-1", "3-LS3-2", "3-LS4-2",
        ),
        21: (
            "3-ESS2-1", "3-ESS2-2", "3-ESS3-1",
        ),
        23: (
            "4-PS3-1", "4-PS3-2", "4-PS3-3", "4-PS3-4", "4-ESS3-1",
        ),
        24: (
            "4-PS4-1", "4-PS4-3",
        ),
        25: (
            "4-PS4-2", "4-LS1-1", "4-LS1-2",
        ),
        26: (
            "4-ESS1-1", "4-ESS2-1", "4-ESS2-2", "4-ESS3-2",
        ),
        28: (
            "5-PS1-1", "5-PS1-2", "5-PS1-3", "5-PS1-4",
        ),
        29: (
            "5-PS3-1", "5-LS1-1", "5-LS2-1",
        ),
        30: (
            "5-ESS2-1", "5-ESS2-2", "5-ESS3-1",
        ),
        31: (
            "5-PS2-1", "5-ESS1-1", "5-ESS1-2",
        ),
        32: (
            "3-5-ETS1-1", "3-5-ETS1-2", "3-5-ETS1-3",
        ),
        35: (
            "MS-PS1-1", "MS-PS1-3", "MS-PS1-4",
        ),
        37: (
            "MS-PS1-2", "MS-PS1-5", "MS-PS1-6",
        ),
        38: (
            "MS-PS2-1", "MS-PS2-2", "MS-PS2-3", "MS-PS2-4", "MS-PS2-5",
        ),
        40: (
            "MS-PS3-1", "MS-PS3-2", "MS-PS3-3", "MS-PS3-4", "MS-PS3-5",
        ),
        42: (
            "MS-PS4-1", "MS-PS4-2", "MS-PS4-3",
        ),
        45: (
            "MS-LS1-1", "MS-LS1-2", "MS-LS1-3", "MS-LS1-8",
        ),
        47: (
            "MS-LS1-6", "MS-LS1-7", "MS-LS2-1", "MS-LS2-3", "MS-LS2-4",
        ),
        49: (
            "MS-LS2-2", "MS-LS2-5",
        ),
        50: (
            "MS-LS1-4", "MS-LS1-5", "MS-LS3-1", "MS-LS3-2", "MS-LS4-5",
        ),
        52: (
            "MS-LS4-1", "MS-LS4-2", "MS-LS4-3", "MS-LS4-4", "MS-LS4-6",
        ),
        56: (
            "MS-ESS1-1", "MS-ESS1-2", "MS-ESS1-3",
        ),
        57: (
            "MS-ESS1-4", "MS-ESS2-2", "MS-ESS2-3",
        ),
        58: (
            "MS-ESS2-1", "MS-ESS2-4", "MS-ESS3-1",
        ),
        59: (
            "MS-ESS2-5", "MS-ESS2-6", "MS-ESS3-5",
        ),
        60: (
            "MS-ESS3-2", "MS-ESS3-3", "MS-ESS3-4",
        ),
        63: (
            "MS-ETS1-1", "MS-ETS1-2", "MS-ETS1-3", "MS-ETS1-4",
        ),
        68: (
            "HS-PS1-1", "HS-PS1-3", "HS-PS1-8", "HS-PS2-6",
        ),
        70: (
            "HS-PS1-2", "HS-PS1-4", "HS-PS1-5", "HS-PS1-6", "HS-PS1-7",
        ),
        72: (
            "HS-PS2-1", "HS-PS2-2", "HS-PS2-3", "HS-PS2-4", "HS-PS2-5",
        ),
        74: (
            "HS-PS3-1", "HS-PS3-2", "HS-PS3-3", "HS-PS3-4", "HS-PS3-5",
        ),
        76: (
            "HS-PS4-1", "HS-PS4-2", "HS-PS4-3", "HS-PS4-4", "HS-PS4-5",
        ),
        80: (
            "HS-LS1-1", "HS-LS1-2", "HS-LS1-3",
        ),
        81: (
            "HS-LS1-5", "HS-LS1-6", "HS-LS1-7", "HS-LS2-3", "HS-LS2-4", "HS-LS2-5",
        ),
        83: (
            "HS-LS2-1", "HS-LS2-2", "HS-LS2-6", "HS-LS2-7", "HS-LS2-8", "HS-LS4-6",
        ),
        85: (
            "HS-LS1-4", "HS-LS3-1", "HS-LS3-2", "HS-LS3-3",
        ),
        87: (
            "HS-LS4-1", "HS-LS4-2", "HS-LS4-3", "HS-LS4-4", "HS-LS4-5",
        ),
        92: (
            "HS-ESS1-1", "HS-ESS1-2", "HS-ESS1-3", "HS-ESS1-4",
        ),
        94: (
            "HS-ESS1-5", "HS-ESS1-6", "HS-ESS2-1",
        ),
        96: (
            "HS-ESS2-2", "HS-ESS2-3", "HS-ESS2-5", "HS-ESS2-6", "HS-ESS2-7",
        ),
        98: (
            "HS-ESS2-4", "HS-ESS3-5",
        ),
        99: (
            "HS-ESS3-1", "HS-ESS3-2", "HS-ESS3-3", "HS-ESS3-4", "HS-ESS3-6",
        ),
        102: (
            "HS-ETS1-1", "HS-ETS1-2", "HS-ETS1-3", "HS-ETS1-4",
        ),
    },
}

_BY_CODE = {sha: {code: page for page, codes in table.items() for code in codes}
            for sha, table in _TABLES.items()}


def reference_pages(digest, codes):
    """Expose only the requested grade's indicators, never an incomplete page map."""
    pages = _BY_CODE.get(digest)
    if not pages or not pages.keys() >= codes:
        return {}
    return {code: pages[code] for code in sorted(codes)}
