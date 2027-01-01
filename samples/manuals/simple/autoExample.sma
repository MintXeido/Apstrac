
str:
    myStringEntry1, helloWorld!,
    myStringEntry2, "Hello World! Quoted due to the spaces, beginning spaces are ignored.",
    myStringEntry3, 'Hello World! Quoted due to the spaces, beginning spaces are ignored.';
int:
    myNumberEntry1, -12,
    myNumberEntry2, 9,
    myNumberEntry3, 50004285,
    myNumberEntry4, 1.2222;
boo:
    myBoolEntry1, true,
    myBoolEntry2, false,
    myBoolEntry3, 1,
    myBoolEntry4, 0,
    myBoolEntry5, y,
    myBoolEntry6, n,
    myBoolEntry7, yes,
    myBoolEntry8, no;
any:
    myDynamicEntry1, bonjour,
    myDynamicEntry2, 43,
    myDynamicEntry3, true;
arr:
    myArray1:
        str, 'a',
        str, 'b',
        str, 'c',
        str, 'd',
        str, 'e'
    ;
    myArray2:
        int, 1,
        int, 2,
        int, 3,
        int, 4,
        int, 5
    ;
;
rec:
    myDict1:
        str, myFavFood1, 'cookies',
        str, myFavFood2, 'waffles',
        str, myFavFood3, 'spaghetti',
        str, myFavFood4, 'ice cream',
        str, myFavFood5, 'chicken'
    ;
    myDict2:
        int, myFavFood1Ammount, 1,
        int, myFavFood2Ammount, 5,
        int, myFavFood3Ammount, 2,
        int, myFavFood4Ammount, 12,
        int, myFavFood5Ammount, 3
    ;
;