
roo, myLiteralRootContainer: 
    str, blahblah, 
        roo, {
            str, bleuhbleuh, 
                str, blublu,
                    str, blueblue
            \ str, bwahbwah,
                str, wahwah,
                    str, wawa
        }
    \ str, re,
        str, rea,
            str, read,
                str, ready;

roo, myOptimizedRootContainer[str,roo[str]\str,...]: 
    blahblah, 
        {
            bleuhbleuh, 
                blublu,
                    blueblue
            \ bwahbwah,
                wahwah,
                    wawa
        }
    \ re,
        rea,
            read,
                ready;

