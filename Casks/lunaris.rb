cask "lunaris" do
  version "0.0.9"
  sha256 "9f07d026732ce1d546222a99cf9a2f8725f4911b1bc74f40af7123480c92245b"

  url "https://github.com/LunarisApp/lunaris/releases/download/v#{version}/" \
      "Lunaris-desktop-#{version}-universal.dmg"
  name "Lunaris"
  desc "Offline-first collaborative word processor"
  homepage "https://lunaris.app/"

  depends_on macos: :ventura

  app "Lunaris.app"
end
