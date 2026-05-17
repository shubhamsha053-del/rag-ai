# convert the videos into mp3
#import os
#mport subprocess

#files = os.listdir("videos")
#for file in files:
#    video_number = file.split(" -")[0].split(" #")[1]
 #   file_name = file.split(" | ")[0]
  #  print(video_number, file_name)
  #  subprocess.run(["ffmpeg", "-i", f"videos/{file}", f"audios/{video_number}_{file_name}.mp3"])
import os
import subprocess

os.makedirs("audios", exist_ok=True)

for file in os.listdir("videos"):
    num = file.split("#")[1].split(" -")[0].strip()
    name = file.split(" | ")[0].strip()
    subprocess.run(["ffmpeg", "-i", f"videos/{file}", "-vn", f"audios/{num}_{name}.mp3"])