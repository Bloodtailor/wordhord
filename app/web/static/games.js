/* The wing-games entry point: the kit and the game files have loaded,
   so run whichever game this page asked for. Kept as its own file because
   load order is the contract — game-kit.js, then the game files, then
   this. */
"use strict";
GameKit.start();
