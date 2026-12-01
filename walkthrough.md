### Minecraft Redub

## Day 1

Hey everyone and welcome to a new project I thought was easy and fun and doable when I thought of it but is actually much harder and more time consuming than I could have possibly imagined.

It all started yesterday, when I saw a mod for Minecraft where all the block textures were replaced by painted replicas. I thought that was so cool and interesting. 
Unforunately, I am not artistically inclined, so I instead decided to replace all the audio files with audio files of my own. 

I booted up the old PC and figured out the basics of resource pack creation, and after a half hour I felt comfortable enough to crack open the index file (where the list of audio files reside) and see what I have to look forwards to.

Boom. 4405 audio files. Not only would I have to record for weeks, I now also feel the need to automate the file generation and creation. The project has ballooned in size, but I'm no quitter.

First, I need to write a program that does a few things. I need to be able to open the index file and go to the most recent unchanged audio file. Then, I need to be able to listen to it, record the new noise, trim the resulting audio to match the old one, generate all relevant file structures in the assets folder, and then save the file in the correct format. Then I need to record that the file has already been created, and then move on to the next unchanged audio file. Ideally, I would have a visualization of the audio file above and a visualization of the recording right underneath, so I could see that the peaks and valleys are similar and what not. I also need the ability to re-record an audio if the recording is bad. I also need to avoid the sound of keypresses that toggle the recording itself.

And then I gotta do that 4 thousand times. Let's get to it.

## Day 2

This is a small update, just cleaned up the file structure and uploaded to git. I looked online to see if there is anything that does this already, like a program or a mod of some kind. But I can't seem to find anything. Cool!

Also renamed this from "SoundSwitchinator" to "MinecraftRedub". Maybe someone else looking to do the same thing can use this in the future :p

## Day 3

I've found some videos where people have replaced some sounds with their voice, but not on this scale. On a smaller scale, automating it has no point, so there is still some utility for this project.

First, I've found that it is helpful to keep an "objects" folder at the root that is just a copy/paste of all the sounds that we are going to be replacing. I will replace this with a dynamic download later probably, but it seems best not to attatch a billion random files to the main project that need to be replaced on updates anyway.

Most of today was spent putting together the building blocks of the project. I generated a skeleton for the UI and then defined a bunch of functions for things we want the program to do. It took a decent chunk of time to get functionality up and running, as well as a restructure of our folders. Everything is technically working at the moment, but the problem with generating any code at all is having to go back in and remove the waste. 

There are a couple things that we need to do before we start our first recording. First, we can make our search more efficient by using a binary search instead of a linear one to find the next sound to record. We also need a check at the end to make sure that all the files have been recorded. There are buttons with duplicate purposes, and the canvas painting should be real-time. The UI is super ugly and needs to be redone entirely, and I have some ideas for some fun MSPaint backgrounds to make the hours of recording less depressing. We also need a button to compress and then output the resource pack, preferably in the correct folder (with a spot for the name), and it really would not hurt to allow for multiple "redub profiles" to exist at the same time, like when you AND your friend are redubbing at the same time. We need to make sure that the scale for the new recording matches the scale for the default recording (to compare the two better). Lastly, we need to be able to add time on the back and front (a negative trim) to center the recording correctly, and also cap the new recording to the size of the old one.

I was given a nice start, but theres a lot to do from here.

## Day 4

A lot of the changes that I wanted to make have been made. Now the program is more or less functional. There are still some pain points relating to the UI, as well as some trouble im having with the previous/next buttons (i want to view my previous try at recreation when i go back so i can see in the moment if the recording should be re-recorded). Regardless, we hit strong progress and i got a couple recordings in. The most technical part of this was creating another set of audio sliders to pad the recorded audio, and hooking up both sets of sliders to themselves so that we couldn't overlap the start and end locations for the crops. Also adding more bars in the canvas. 

The only sad part is that the recordings created so far are of cave audio (since its the first), which is to my knowledge just random orchestral hits. Which sound bad and weird to recreate with only your mouth. Only 4400 to go!

## Day 5

Everything is pretty much usable right now. The only things I want to change are making it prettier and adding "profiles" for different groups of audios you'd want to dub. Like a group including just animal noises, for those who don't want to dub cave sounds lol.

I had some major issues today, one of my audio clips wasn't saving and would instead just crash the entire program. When I would go back, an audio .ogg file would be saved in the tree, but it wouldn't contain the actual audio, instead just corrupted garbage. The audio file in question was only the very first one, so I originally thought it had to do with some weird array counter at zero error or something, but it was actually completely unrelated. Turns out that the encoder I was using couldn't handle arbitrary khz ranges, so now we downsample before we save to make sure things can actually be held in data. We can also check this by opening the files, something I was just not doing because I was lazy.

Anyway things are good, going to plan some design changes and then I guess we start churning out recordings! Oh yeah and make an actual readme.md so that people know how to use this and what this is. Cool!!!

## Day 6

First I fixed an "issue" that was bothering me. Basically, pressing buttons didn't cut off audio, so you'd just waste time waiting for clips to finish. That was like 10 lines of code and makes the experience so much better. I rebound playing the old sound to "w" or "up arrow" as well, I don't know why I chose "p" of all keybinds. Horrific choice haha. I've also decided to name the profiles I was yabbing about earlier "bundles" cause its cute.

The issue I'm running into right now is the right data structure to handle all the bundles. Ideally, clicking on an item in the bundle takes you to the recording of the item. Right now we have a big json object, but nothing relational. We really need something that can correlate index, filepath, a variable for whether or not it is used in the savestate, and maybe even another boolean for whether or not it has audio attached to it. I'm trying to think of anything else we might need but IDK if future proofing is what i should be focusing on. 

Unfortunately progression is also not tracked correctly if you go previous or next, because I didn't think of that. And I have to change it anyway for the bundles. Blergh.

## Day 7

Instead of resting, we took steps towards bundle functionality. After fixing some random bullshit that was bothering me, we added the ability to choose which sounds we are to record, and to skip around and choose sounds a lot easier. This is also interfaced with our "next", "previous", and "completion %" things that we made previously.

In terms of other stuff to add, I want to prepackage some "bundles" with the program with escalating difficulties of redubbing. And also I would really like to auto create duplicate sounds for when you dub over a sound that has multiple takes. For example there are many different placing sounds so that placing many of the same block doesn't sound repetitive. However dubbing each block four times is beyond tedious, so there's probably something I can do there, maybe a toggle or something I am not yet sure.

Yippee we are almost there.

## Day 8

I added the toggle for hiding repeat sounds, and also basic bundle functionality. I'm having some trouble with UI for the bundle panes as well as displaying the description of the bundles themselves. I may also need to change the name of the button that launches the Bundles Pane so that people click on it first.

After this I touch up the UI with a more personal style and bam that's the program. I know it shows that I've only worked on this 8 days but the 8 days in question have been like 5-7 hour days sporadically through the month in between other coding projects [like fixing up my website at https://rohanakki.com ;D]. It has been annoying to fumble around with, considering how abstract the code is (for both future-proofing and use by others), but I really want to finish this so I can move on to some other things I am excited about.

## Day 9-12

Took a bit of a break from writing this because I got stuck on items for weeks and then got a headache thinking about writing it out. Basically there was a long-standing issue in which audios that were too long kept getting fricked whenever they saved, but it turned out to be a bug in the library itself that could be fixed by chunking up saves into blocks or something. After that I realized that the single file setup was legit evil to read after I felt physically ill scrolling up and down all the time, so I split it up into a billion smaller files that are much easier to parse and read. As an added bonus I could actually modularize some things as well, so epic score win there! yay!!

Finally I have also been hitting MSPaint up to try some UI designs but all of them suck. I tried to structure everything so that the audio canvases were eyes and the buttons were the mouth of a Steve or a skeleton head or something but I ended up just having too many buttons and it just looked profoundly ugly. I felt bad to be a human and was reminded why I don't make physical art. Anyway, I will continue to hammer away at that until I break through! I think I can also trim down a few buttons and restructure some things as well to make things feel better. Maybe scope creep a little. Who knows...

I hope someone uses this one day lol.